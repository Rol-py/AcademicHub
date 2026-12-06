"""Track timetable lectures as dated journal activities.

A :class:`~academics.models.TimetableSession` describes a repeating weekly
pattern, so attendance cannot be recorded on it directly. This module
materialises each upcoming occurrence as a journal
:class:`~journal.models.Activity` (``activity_type="lecture"``, linked back to
its timetable session). Once that activity exists it takes part in the normal
activity status lifecycle, appears in the journal's daily list and is counted
in analytics — without introducing a second, competing activity model.
"""

from __future__ import annotations

from datetime import date, timedelta

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from academics.models import TimetableSession

from .models import Activity
from .services import create_activity

#: How many days of lecture occurrences the dashboard tracks at once.
TRACKING_DAYS = 7

#: Statuses that still need an outcome from the student.
OPEN_LECTURE_STATUSES = ("planned", "in_progress")


def lecture_title(session: TimetableSession) -> str:
    """Return the consistent title used for tracked lecture activities."""

    return f"{session.course.code} — {session.course.name}"


def _find_activity(session: TimetableSession, day: date) -> Activity | None:
    """Find an existing activity for one lecture occurrence, if any.

    A lecture manually recorded from the timetable carries the session link;
    an older hand-typed entry may only match on title and date. Prefer the
    linked record so a rescheduled replacement is returned before any loose
    duplicate.
    """

    return (
        Activity.objects.filter(
            date=day,
            activity_type="lecture",
        )
        .filter(
            Q(timetable_session=session)
            | Q(
                timetable_session__isnull=True,
                title=lecture_title(session),
                course=session.course,
            )
        )
        .order_by("-timetable_session_id", "pk")
        .first()
    )


@transaction.atomic
def _ensure_activity(session: TimetableSession, day: date) -> Activity:
    """Return the tracked activity, creating a planned one when needed.

    Creating is idempotent: repeated dashboard loads reuse the same row, so a
    status set once (attended, missed or cancelled) is never overwritten.
    """

    activity = _find_activity(session, day)
    if activity is not None:
        return activity
    return create_activity(
        title=lecture_title(session),
        activity_type="lecture",
        course=session.course,
        date=day,
        start_time=session.start_time,
        end_time=session.end_time,
        location=session.venue.name,
        timetable_session=session,
        status="planned",
    )


def upcoming_lectures(
    start: date | None = None,
    days: int = TRACKING_DAYS,
    limit: int | None = None,
) -> list[dict]:
    """Return upcoming lecture occurrences with their tracked activity.

    Each row contains the weekly ``session``, the concrete ``date``, the linked
    ``activity`` and display helpers used by the dashboard. Lectures that have
    already finished today are omitted; past days are never back-filled.
    """

    start = start or timezone.localdate()
    now = timezone.localtime()
    today = now.date()
    now_time = now.time()
    sessions = list(TimetableSession.objects.select_related("course", "venue").all())

    rows: list[dict] = []
    for offset in range(max(days, 0)):
        day = start + timedelta(days=offset)
        for session in sessions:
            if session.day != day.weekday():
                continue
            if day == today and session.end_time <= now_time:
                continue
            activity = _ensure_activity(session, day)
            is_today = day == today
            rows.append(
                {
                    "date": day,
                    "session": session,
                    "activity": activity,
                    "is_today": is_today,
                    "is_now": is_today
                    and session.start_time <= now_time < session.end_time,
                    "status": activity.status,
                    "status_label": activity.get_status_display(),
                    "is_open": activity.status in OPEN_LECTURE_STATUSES,
                }
            )

    rows.sort(
        key=lambda row: (row["date"], row["session"].start_time, row["session"].pk)
    )
    return rows[:limit] if limit else rows


def lecture_summary(start: date, end: date) -> dict:
    """Count tracked and manual lecture outcomes in an inclusive date window."""

    queryset = Activity.objects.filter(
        date__range=(start, end), activity_type="lecture"
    ).exclude(status="rescheduled")
    counts = queryset.aggregate(
        total=Count("id"),
        pending=Count("id", filter=Q(status__in=OPEN_LECTURE_STATUSES)),
        completed=Count("id", filter=Q(status="completed")),
        missed=Count("id", filter=Q(status="missed")),
        cancelled=Count("id", filter=Q(status="cancelled")),
        tracked=Count("id", filter=Q(timetable_session__isnull=False)),
    )
    counts["attendance_percent"] = (
        round(counts["completed"] / counts["total"] * 100)
        if counts["total"]
        else 0
    )
    return counts


def _pending_queryset():
    today = timezone.localdate()
    return Activity.objects.filter(
        activity_type="lecture",
        status__in=OPEN_LECTURE_STATUSES,
        date__lte=today + timedelta(days=TRACKING_DAYS),
    )


def pending_lecture_count() -> int:
    """Count open lecture activities due now or within the tracking window."""

    return _pending_queryset().count()


def pending_lectures(limit: int = 5) -> list[Activity]:
    """Past-due or open lecture activities that still need an outcome."""

    return list(
        _pending_queryset()
        .select_related("course")
        .order_by("date", "start_time", "title")[:limit]
    )
