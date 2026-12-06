"""Scheduling, delivery, retries and reporting for notifications.

The scheduler is deliberately server-side. Browser permission alone never
creates a reminder: :func:`collect_reminders` must run (via the management
command or a cron/Task Scheduler entry) before anything is queued, and
:func:`deliver_due` must run before anything is pushed.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from . import push, scheduling
from .models import (
    DELIVERY_EXPIRED,
    DELIVERY_FAILED,
    DELIVERY_SUCCESS,
    STATUS_CANCELLED,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENT,
    STATUS_SKIPPED,
    CATEGORY_CHOICES,
    CATEGORY_SYSTEM,
    CATEGORY_TEST,
    DeviceSubscription,
    Notification,
    NotificationDelivery,
    NotificationPreference,
)

logger = logging.getLogger("notifications")

User = get_user_model()


# ---------------------------------------------------------------------------
# Collection
# ---------------------------------------------------------------------------


def collect_reminders(now=None, user=None, dry_run: bool = False) -> dict:
    """Create any reminder rows that should exist inside the current window.

    Duplicate prevention is enforced by the unique ``dedupe_key``: a reminder
    that already exists is never created a second time.
    """

    now = now or timezone.now()
    window_start, window_end = scheduling.window(now)

    if user is not None:
        users = [user]
    else:
        users = list(User.objects.filter(is_active=True))

    created = 0
    skipped_existing = 0
    candidates_seen = 0

    for owner in users:
        pref = NotificationPreference.for_user(owner)
        candidates = scheduling.collect_candidates(
            pref, owner, now, window_start, window_end
        )
        candidates_seen += len(candidates)
        for candidate in candidates:
            if dry_run:
                continue
            _, was_created = Notification.objects.get_or_create(
                dedupe_key=candidate.dedupe_key,
                defaults={
                    "user": owner,
                    "category": candidate.category,
                    "title": candidate.title,
                    "body": candidate.body,
                    "url": candidate.url,
                    "source_type": candidate.source_type,
                    "source_id": candidate.source_id,
                    "scheduled_for": candidate.fire_at,
                    "status": STATUS_PENDING,
                },
            )
            if was_created:
                created += 1
            else:
                skipped_existing += 1

    return {
        "window_start": window_start,
        "window_end": window_end,
        "candidates": candidates_seen,
        "created": created,
        "duplicates_prevented": skipped_existing,
        "dry_run": dry_run,
    }


# ---------------------------------------------------------------------------
# Delivery
# ---------------------------------------------------------------------------


def _payload(notification: Notification) -> dict:
    return {
        "id": notification.pk,
        "title": notification.title,
        "body": notification.body,
        "url": notification.url or "/",
        "category": notification.category,
        "tag": notification.dedupe_key,
    }


def deliver_notification(notification: Notification, now=None) -> dict:
    """Attempt delivery of one notification to every active device."""

    now = now or timezone.now()
    pref = NotificationPreference.for_user(notification.user)

    if notification.status in {STATUS_CANCELLED}:
        return {"notification": notification.pk, "status": notification.status, "delivered": 0}

    if not pref.push_enabled:
        notification.status = STATUS_SKIPPED
        notification.last_error = "Push delivery is switched off in notification preferences."
        notification.save(update_fields=["status", "last_error", "updated_at"])
        return {"notification": notification.pk, "status": notification.status, "delivered": 0}

    if not push.vapid_configured():
        notification.status = STATUS_SKIPPED
        notification.last_error = "The server has no VAPID keys configured, so nothing was sent."
        notification.save(update_fields=["status", "last_error", "updated_at"])
        return {"notification": notification.pk, "status": notification.status, "delivered": 0}

    subscriptions = list(
        DeviceSubscription.objects.filter(user=notification.user, is_active=True)
    )
    if not subscriptions:
        notification.status = STATUS_SKIPPED
        notification.last_error = "No active device subscriptions for this account."
        notification.save(update_fields=["status", "last_error", "updated_at"])
        return {"notification": notification.pk, "status": notification.status, "delivered": 0}

    payload = _payload(notification)
    delivered = 0
    expired = 0

    for subscription in subscriptions:
        delivery, _ = NotificationDelivery.objects.get_or_create(
            notification=notification,
            subscription=subscription,
        )
        result = push.send_web_push(subscription.subscription_info(), payload)
        delivery.attempts += 1

        if result.ok:
            delivery.status = DELIVERY_SUCCESS
            delivery.http_status = result.status
            delivery.error = ""
            delivery.sent_at = now
            subscription.failure_count = 0
            subscription.last_success_at = now
            subscription.last_error = ""
            subscription.save(
                update_fields=[
                    "failure_count",
                    "last_success_at",
                    "last_error",
                    "updated_at",
                ]
            )
            delivered += 1
        elif result.expired:
            delivery.status = DELIVERY_EXPIRED
            delivery.http_status = result.status
            delivery.error = result.error or "Subscription is no longer valid."
            subscription.is_active = False
            subscription.last_failure_at = now
            subscription.last_error = "Subscription expired or was revoked."
            subscription.save(
                update_fields=[
                    "is_active",
                    "last_failure_at",
                    "last_error",
                    "updated_at",
                ]
            )
            expired += 1
        else:
            delivery.status = DELIVERY_FAILED
            delivery.http_status = result.status
            delivery.error = (result.error or "Push delivery failed.")[:300]
            subscription.failure_count += 1
            subscription.last_failure_at = now
            subscription.last_error = delivery.error
            subscription.save(
                update_fields=[
                    "failure_count",
                    "last_failure_at",
                    "last_error",
                    "updated_at",
                ]
            )
        delivery.save()

    notification.attempts += 1
    max_attempts = int(getattr(settings, "NOTIFICATION_MAX_ATTEMPTS", 3))
    if delivered:
        notification.status = STATUS_SENT
        notification.sent_at = now
        notification.last_error = ""
    elif notification.attempts >= max_attempts:
        notification.status = STATUS_FAILED
        notification.last_error = "All delivery attempts failed. See per-device detail."
    else:
        notification.status = STATUS_PENDING
        notification.last_error = "Delivery failed; will retry."
    notification.save(
        update_fields=["attempts", "status", "sent_at", "last_error", "updated_at"]
    )

    return {
        "notification": notification.pk,
        "status": notification.status,
        "delivered": delivered,
        "expired": expired,
    }


def deliver_due(now=None, limit: int | None = None) -> dict:
    """Deliver every pending notification whose time has come."""

    now = now or timezone.now()
    queryset = (
        Notification.objects.filter(status=STATUS_PENDING, scheduled_for__lte=now)
        .select_related("user")
        .order_by("scheduled_for", "pk")
    )
    if limit:
        queryset = queryset[:limit]

    sent = failed = skipped = 0
    processed = 0
    for notification in queryset:
        outcome = deliver_notification(notification, now=now)
        processed += 1
        status = outcome["status"]
        if status == STATUS_SENT:
            sent += 1
        elif status == STATUS_FAILED:
            failed += 1
        elif status == STATUS_SKIPPED:
            skipped += 1

    return {
        "processed": processed,
        "sent": sent,
        "failed": failed,
        "skipped": skipped,
        "pending": Notification.objects.filter(status=STATUS_PENDING).count(),
    }


# ---------------------------------------------------------------------------
# Scheduler entry point
# ---------------------------------------------------------------------------


def run_scheduler(now=None, user=None, collect: bool = True, deliver: bool = True, dry_run: bool = False) -> dict:
    """One scheduler pass: create due reminders, then deliver due ones."""

    now = now or timezone.now()
    summary: dict = {"ran_at": now}
    if collect:
        summary["collect"] = collect_reminders(now=now, user=user, dry_run=dry_run)
    if deliver and not dry_run:
        summary["deliver"] = deliver_due(now=now)
    logger.info("Notification scheduler pass: %s", summary)
    return summary


# ---------------------------------------------------------------------------
# Test notification
# ---------------------------------------------------------------------------


def create_test_notification(user, now=None) -> Notification:
    """Queue an immediate test notification and try to deliver it now."""

    now = now or timezone.now()
    notification = Notification.objects.create(
        user=user,
        category=CATEGORY_TEST,
        title="Academic Hub test notification",
        body=(
            "If you can see this, push delivery reached this device. "
            "Permission alone does not schedule reminders — the server scheduler does."
        ),
        url="/notifications/",
        dedupe_key=f"test:{user.pk}:{timezone.now().timestamp()}",
        source_type="test",
        scheduled_for=now,
        status=STATUS_PENDING,
    )
    return notification


# ---------------------------------------------------------------------------
# Reporting helpers
# ---------------------------------------------------------------------------


def unread_count(user) -> int:
    return Notification.objects.filter(user=user, is_read=False).exclude(
        status=STATUS_CANCELLED
    ).count()


def mark_all_read(user) -> int:
    now = timezone.now()
    return Notification.objects.filter(user=user, is_read=False).update(
        is_read=True, read_at=now, updated_at=now
    )


def dashboard_summary(user, now=None) -> dict:
    """Notification figures for the dashboard and navigation badge."""

    now = now or timezone.now()
    base = Notification.objects.filter(user=user)
    counts = base.aggregate(
        total=Count("id"),
        unread=Count("id", filter=Q(is_read=False)),
        pending=Count("id", filter=Q(status=STATUS_PENDING)),
        sent=Count("id", filter=Q(status=STATUS_SENT)),
        failed=Count("id", filter=Q(status=STATUS_FAILED)),
        skipped=Count("id", filter=Q(status=STATUS_SKIPPED)),
    )
    pref = NotificationPreference.for_user(user)
    return {
        "notification_counts": counts,
        "unread_notification_count": counts["unread"],
        "recent_notifications": list(base.order_by("-scheduled_for")[:5]),
        "preference": pref,
        "device_count": DeviceSubscription.objects.filter(
            user=user, is_active=True
        ).count(),
        "push_ready": push.vapid_configured(),
        "vapid_configured": push.vapid_configured(),
    }


def category_choices() -> tuple:
    return CATEGORY_CHOICES


def system_notification(user, title: str, body: str, url: str = "/notifications/") -> Notification:
    """Create a one-off in-app system notification (no dedupe collisions)."""

    return Notification.objects.create(
        user=user,
        category=CATEGORY_SYSTEM,
        title=title,
        body=body,
        url=url,
        dedupe_key=f"system:{user.pk}:{timezone.now().timestamp()}",
        source_type="system",
        scheduled_for=timezone.now(),
        status=STATUS_PENDING,
    )
