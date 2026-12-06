"""Build and deliver scheduled system notifications.

The scheduler is intentionally simple and idempotent: every candidate reminder
has a stable dedupe key, so running it every minute or every five minutes can
never create duplicate notifications. Web Push is the only delivery channel;
there is no imitation notification feed inside the application.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from django.utils import timezone

from .models import (
    NotificationLog,
    PushSubscription,
    StudySession,
    Task,
    TimetableEntry,
    UserSettings,
    WorkoutDay,
)
from .push import PushResult, send_web_push, vapid_configured

logger = logging.getLogger("hub.scheduler")


@dataclass(frozen=True)
class DispatchResult:
    key: str
    sent: bool
    reason: str = ""


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _within(now_minutes: int, target_minutes: int, window: int) -> bool:
    return target_minutes <= now_minutes < target_minutes + window


def _aware_day(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.min), timezone.get_current_timezone())


def _deliver(user, settings_obj: UserSettings, key: str, category: str, title: str, body: str, url: str, now) -> DispatchResult:
    """Deliver one reminder once, recording the outcome for debugging."""

    if NotificationLog.objects.filter(dedupe_key=key).exists():
        return DispatchResult(key, False, "already-sent")

    subscriptions = list(PushSubscription.objects.filter(user=user, is_active=True))
    if not subscriptions:
        return DispatchResult(key, False, "no-device")

    if not vapid_configured():
        NotificationLog.objects.create(
            user=user,
            dedupe_key=key,
            category=category,
            title=title,
            body=body,
            status="failed",
            error="Push is not configured on this server.",
        )
        return DispatchResult(key, False, "push-not-configured")

    payload = {
        "title": title,
        "body": body,
        "url": url,
        "tag": key[:100],
        "timestamp": int(now.timestamp() * 1000),
    }

    any_success = False
    errors: list[str] = []
    for subscription in subscriptions:
        result: PushResult = send_web_push(subscription.as_subscription_info(), payload)
        if result.ok:
            any_success = True
            continue
        errors.append(result.error)
        if result.expired:
            subscription.is_active = False
            subscription.save(update_fields=["is_active"])
        elif result.status is not None:
            subscription.save(update_fields=["last_seen_at"])

    NotificationLog.objects.create(
        user=user,
        dedupe_key=key,
        category=category,
        title=title,
        body=body,
        status="sent" if any_success else "failed",
        error="" if any_success else (errors[0] if errors else "Delivery failed.")[:300],
    )
    return DispatchResult(key, any_success, "" if any_success else "delivery-failed")


def dispatch_due_notifications(user, now=None) -> list[DispatchResult]:
    """Evaluate every reminder rule for *user* and deliver what is due."""

    settings_obj = UserSettings.for_user(user)
    if not settings_obj.notifications_enabled:
        return []

    now = timezone.localtime(now or timezone.now())
    today = now.date()
    now_minutes = now.hour * 60 + now.minute
    results: list[DispatchResult] = []

    # -- Study session reminders -------------------------------------------
    if settings_obj.study_notifications:
        sessions = (
            StudySession.objects.filter(user=user, date=today, status="planned")
            .prefetch_related("courses")
            .order_by("start_time")
        )
        for session in sessions:
            subject = ", ".join(course.code for course in session.courses.all()) or "Study"
            start = _minutes(session.start_time)
            if _within(now_minutes, start - 10, 20):
                results.append(
                    _deliver(
                        user,
                        settings_obj,
                        f"study-start:{session.pk}:{today.isoformat()}",
                        "study",
                        "Study session soon",
                        f"{subject} — {session.topics} at {session.start_time:%H:%M}.",
                        "/#academics",
                        now,
                    )
                )
            end = _minutes(session.end_time)
            if _within(now_minutes, end, 90):
                results.append(
                    _deliver(
                        user,
                        settings_obj,
                        f"study-end:{session.pk}:{today.isoformat()}",
                        "study",
                        "Study session finished",
                        f"{subject} — {session.topics}. Mark it complete if you are done.",
                        "/#academics",
                        now,
                    )
                )

    # -- Lectures and tutorials --------------------------------------------
    if settings_obj.lecture_notifications:
        entries = (
            TimetableEntry.objects.filter(user=user, day=today.weekday())
            .select_related("course")
            .order_by("start_time")
        )
        for entry in entries:
            start = _minutes(entry.start_time)
            if _within(now_minutes, start - 15, 20):
                where = f" in {entry.venue}" if entry.venue else ""
                results.append(
                    _deliver(
                        user,
                        settings_obj,
                        f"lecture:{entry.pk}:{today.isoformat()}",
                        "lecture",
                        f"{entry.get_kind_display()} soon",
                        f"{entry.course.code} at {entry.start_time:%H:%M}{where}.",
                        "/#academics",
                        now,
                    )
                )

    # -- Outstanding tasks --------------------------------------------------
    if settings_obj.task_notifications and _within(now_minutes, 8 * 60, 180):
        outstanding = Task.objects.filter(
            user=user, status="open"
        ).filter(due_date__lte=today)
        count = outstanding.count()
        if count:
            overdue = outstanding.filter(due_date__lt=today).count()
            body = f"{count} task{'s' if count != 1 else ''} need attention"
            if overdue:
                body += f", {overdue} overdue"
            results.append(
                _deliver(
                    user,
                    settings_obj,
                    f"tasks:{today.isoformat()}",
                    "task",
                    "Outstanding tasks",
                    body + ".",
                    "/#overview",
                    now,
                )
            )

    # -- Workout reminder ---------------------------------------------------
    if settings_obj.workout_notifications:
        reminder = _minutes(settings_obj.workout_reminder_time)
        if _within(now_minutes, reminder, 180):
            completed_today = WorkoutDay.objects.filter(
                user=user, date=today, status="completed"
            ).exists()
            if not completed_today:
                results.append(
                    _deliver(
                        user,
                        settings_obj,
                        f"workout:{today.isoformat()}",
                        "workout",
                        "Workout reminder",
                        "No workout recorded today. A short session still counts.",
                        "/#workout",
                        now,
                    )
                )

    return results


def send_test_notification(user, now=None) -> DispatchResult:
    """Send an immediate test push so device setup can be verified."""

    settings_obj = UserSettings.for_user(user)
    now = timezone.localtime(now or timezone.now())
    stamp = now.strftime("%Y%m%d%H%M%S")
    return _deliver(
        user,
        settings_obj,
        f"test:{user.pk}:{stamp}",
        "test",
        "Academic Hub notifications are on",
        "This is a test system notification from your personal workspace.",
        "/#settings",
        now,
    )


def active_device_count(user) -> int:
    return PushSubscription.objects.filter(user=user, is_active=True).count()
