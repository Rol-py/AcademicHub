"""Read-only analytics aggregation across every phase.

Everything here reads records that other phases already own — timetable
sessions, calendar events, study blocks, CR notes, journal activities, tasks and
projects — so the analytics dashboard can never disagree with the underlying
data.

Two honesty rules are enforced deliberately:

* **Time is not mastery.** Hours planned or completed describe time set aside,
  never how well a subject is understood.
* **Only real signals are reported.** :class:`academics.AcademicEvent` has no
  completion flag, so an assignment is only counted as completed when a linked
  journal activity is completed; every other item is reported as upcoming or
  past. There is no separate "engineering" activity type, so practical and
  engineering work is counted under the ``practical`` activity type and shown in
  the full activity-type breakdown.
"""

from __future__ import annotations

from datetime import date, timedelta

from django.db.models import Count, Q
from django.utils import timezone

from academics.models import AcademicEvent, TimetableSession
from journal.lectures import lecture_summary
from journal.models import (
    ACTIVITY_TYPE_CHOICES,
    CRNote,
    Activity,
)
from planner.models import StudySession
from planner.services import totals as study_totals
from planner.services import workload_by_course
from tasks.services import completion_metrics as task_completion_metrics

#: Supported summary windows.
PERIODS = ("daily", "weekly", "monthly")

#: Human labels for the window switch.
PERIOD_LABELS = {
    "daily": "Today",
    "weekly": "This week",
    "monthly": "This month",
}

ACTIVITY_TYPE_LABELS = dict(ACTIVITY_TYPE_CHOICES)


# ---------------------------------------------------------------------------
# Window helpers
# ---------------------------------------------------------------------------


def period_bounds(period: str, today: date) -> tuple[date, date]:
    """Return the inclusive (start, end) dates for a summary window."""

    if period == "daily":
        return today, today
    if period == "monthly":
        start = today.replace(day=1)
        if start.month == 12:
            following = start.replace(year=start.year + 1, month=1)
        else:
            following = start.replace(month=start.month + 1)
        return start, following - timedelta(days=1)
    start = today - timedelta(days=today.weekday())
    return start, start + timedelta(days=6)


def range_label(start: date, end: date, period: str) -> str:
    """Return a short, readable label for a window."""

    if period == "daily":
        return f"{start:%a %d %b %Y}"
    if period == "monthly":
        return f"{start:%B %Y}"
    if start == end:
        return f"{start:%a %d %b %Y}"
    return f"{start:%d %b} – {end:%d %b %Y}"


# ---------------------------------------------------------------------------
# Aggregation helpers
# ---------------------------------------------------------------------------


def _activity_counts(queryset) -> dict:
    """Count activities by status. ``rescheduled`` rows are excluded upstream."""

    return queryset.aggregate(
        total=Count("id"),
        planned=Count("id", filter=Q(status="planned")),
        in_progress=Count("id", filter=Q(status="in_progress")),
        completed=Count("id", filter=Q(status="completed")),
        missed=Count("id", filter=Q(status="missed")),
        cancelled=Count("id", filter=Q(status="cancelled")),
    )


def activity_type_breakdown(queryset) -> list[dict]:
    """Group activities by type with completed/missed counts and bar widths."""

    rows = list(
        queryset.values("activity_type")
        .annotate(
            total=Count("id"),
            completed=Count("id", filter=Q(status="completed")),
            missed=Count("id", filter=Q(status="missed")),
            open=Count("id", filter=Q(status__in=("planned", "in_progress"))),
        )
        .order_by("-total", "activity_type")
    )
    largest = max((row["total"] for row in rows), default=0)
    for row in rows:
        row["label"] = ACTIVITY_TYPE_LABELS.get(
            row["activity_type"], row["activity_type"]
        )
        row["percent"] = round(row["total"] / largest * 100) if largest else 0
    return rows


def assignment_summary(start: date, end: date, today: date) -> dict:
    """Assignment and deadline items, with completion inferred from the journal.

    ``AcademicEvent`` has no completion flag. An item counts as completed only
    when a journal activity linked to it is completed; otherwise it is reported
    as upcoming (not yet due) or past (its date has passed).
    """

    events = list(
        AcademicEvent.objects.select_related("course")
        .filter(date__range=(start, end), event_type__in=("assignment", "deadline"))
        .order_by("date", "start_time", "title")
    )
    ids = [event.pk for event in events]
    completed_ids = set(
        Activity.objects.filter(
            academic_event_id__in=ids, status="completed"
        ).values_list("academic_event_id", flat=True)
    )

    completed = 0
    upcoming = 0
    past = 0
    for event in events:
        event.completed_via_journal = event.pk in completed_ids
        if event.completed_via_journal:
            completed += 1
        elif event.date >= today:
            upcoming += 1
        else:
            past += 1

    total = len(events)
    return {
        "total": total,
        "completed": completed,
        "upcoming": upcoming,
        "past": past,
        "percent": round(completed / total * 100) if total else 0,
        "items": events,
    }


def calendar_summary(start: date, end: date) -> dict:
    """Academic calendar activity grouped by event type."""

    rows = list(
        AcademicEvent.objects.filter(date__range=(start, end))
        .values("event_type")
        .annotate(total=Count("id"))
        .order_by("-total", "event_type")
    )
    labels = dict(AcademicEvent._meta.get_field("event_type").choices)
    total = sum(row["total"] for row in rows)
    for row in rows:
        row["label"] = labels.get(row["event_type"], row["event_type"])
    return {"total": total, "by_type": rows}


def cr_summary(start: date, end: date) -> dict:
    """CR duties recorded in the window, grouped by status.

    ``CRNote`` has no dedicated completion timestamp, so a duty is grouped by
    the date it was recorded and "completed" means its status is resolved or
    archived.
    """

    counts = CRNote.objects.filter(date__range=(start, end)).aggregate(
        total=Count("id"),
        open=Count("id", filter=Q(status="open")),
        in_progress=Count("id", filter=Q(status="in_progress")),
        waiting=Count("id", filter=Q(status="waiting")),
        resolved=Count("id", filter=Q(status="resolved")),
        archived=Count("id", filter=Q(status="archived")),
    )
    counts["completed"] = counts["resolved"] + counts["archived"]
    counts["active"] = counts["open"] + counts["in_progress"] + counts["waiting"]
    counts["percent"] = (
        round(counts["completed"] / counts["total"] * 100) if counts["total"] else 0
    )
    return counts


# ---------------------------------------------------------------------------
# Summary builders
# ---------------------------------------------------------------------------


def build_summary(period: str = "weekly", today: date | None = None) -> dict:
    """Return the full analytics summary for one window."""

    today = today or timezone.localdate()
    if period not in PERIODS:
        period = "weekly"
    start, end = period_bounds(period, today)

    sessions = list(
        StudySession.objects.select_related("course").filter(date__range=(start, end))
    )
    study = study_totals(sessions)
    workload = workload_by_course(sessions)

    activities = Activity.objects.select_related("course").filter(
        date__range=(start, end)
    ).exclude(status="rescheduled")
    counts = _activity_counts(activities)
    breakdown = activity_type_breakdown(activities)
    by_type = {row["activity_type"]: row for row in breakdown}

    assignments = assignment_summary(start, end, today)
    calendar = calendar_summary(start, end)
    cr = cr_summary(start, end)
    tasks = task_completion_metrics(start, end)
    lecture = lecture_summary(start, end)

    return {
        "period": period,
        "period_label": PERIOD_LABELS[period],
        "start": start,
        "end": end,
        "range_label": range_label(start, end, period),
        "today": today,
        "study": study,
        "workload": workload,
        "activity_counts": counts,
        "activity_total": counts["total"],
        "activity_breakdown": breakdown,
        "group_discussion": by_type.get("group_discussion"),
        "practical": by_type.get("practical"),
        "personal_task": by_type.get("personal_task"),
        "assignments": assignments,
        "calendar": calendar,
        "cr": cr,
        "tasks": tasks,
        "lecture": lecture,
        "missed_total": study["missed_count"] + counts["missed"],
        "has_data": bool(
            study["session_count"]
            or counts["total"]
            or lecture["total"]
            or calendar["total"]
            or cr["total"]
            or tasks["created"]
            or tasks["completed"]
        ),
    }


def headline_summaries(today: date | None = None) -> list[dict]:
    """One compact headline row per window, for the daily/weekly/monthly cards."""

    today = today or timezone.localdate()
    rows = []
    for period in PERIODS:
        start, end = period_bounds(period, today)
        sessions = list(
            StudySession.objects.filter(date__range=(start, end))
        )
        study = study_totals(sessions)
        activities = Activity.objects.filter(date__range=(start, end)).exclude(
            status="rescheduled"
        )
        counts = _activity_counts(activities)
        tasks = task_completion_metrics(start, end)
        lecture = lecture_summary(start, end)
        rows.append(
            {
                "period": period,
                "label": PERIOD_LABELS[period],
                "start": start,
                "end": end,
                "range_label": range_label(start, end, period),
                "planned_hours": study["planned_hours"],
                "completed_hours": study["completed_hours"],
                "completion_percent": study["completion_percent"],
                "planned_sessions": study["planned_sessions"],
                "completed_sessions": study["completed_count"],
                "missed": study["missed_count"] + counts["missed"],
                "activities_completed": counts["completed"],
                "lectures_completed": lecture["completed"],
                "lectures_pending": lecture["pending"],
                "tasks_completed": tasks["completed"],
                "tasks_created": tasks["created"],
                "tasks_overdue": tasks["overdue_open"],
            }
        )
    return rows


def day_review_data(day: date) -> dict:
    """Return the auto-filled material for one day's evening review.

    This is the "what I planned / completed / missed" half of the review, drawn
    straight from the timetable, planner, calendar and journal. The written
    reflection is stored separately in :class:`analytics.models.DailyReview`.
    """

    lectures = [
        session
        for session in TimetableSession.objects.select_related("course", "venue")
        if session.day == day.weekday()
    ]
    # Lectures are tracked as journal activities. Attach the outcome to the
    # timetable row and leave it out of the journal list so one lecture is not
    # counted twice in the review.
    tracked = {
        activity.timetable_session_id: activity
        for activity in Activity.objects.filter(
            date=day, activity_type="lecture", timetable_session__isnull=False
        ).exclude(status="rescheduled")
    }
    pending_lectures = []
    completed_lectures = []
    missed_lectures = []
    for session in lectures:
        activity = tracked.get(session.pk)
        session.tracking = activity
        session.tracking_status = activity.status if activity else "planned"
        session.tracking_status_label = (
            activity.get_status_display() if activity else "Pending"
        )
        if session.tracking_status == "completed":
            completed_lectures.append(session)
        elif session.tracking_status == "missed":
            missed_lectures.append(session)
        elif session.tracking_status in ("planned", "in_progress"):
            pending_lectures.append(session)

    study = list(
        StudySession.objects.select_related("course")
        .filter(date=day)
        .exclude(status="rescheduled")
        .order_by("start_time")
    )
    activities = list(
        Activity.objects.select_related("course")
        .filter(date=day)
        .exclude(status="rescheduled")
        .exclude(activity_type="lecture", timetable_session__isnull=False)
        .order_by("start_time", "title")
    )
    events = list(
        AcademicEvent.objects.select_related("course")
        .filter(date=day)
        .order_by("start_time", "title")
    )

    completed_study = [block for block in study if block.status == "completed"]
    missed_study = [block for block in study if block.status == "missed"]
    completed_activities = [
        item for item in activities if item.status == "completed"
    ]
    missed_activities = [item for item in activities if item.status == "missed"]

    return {
        "day": day,
        "is_today": day == timezone.localdate(),
        "lectures": lectures,
        "pending_lectures": pending_lectures,
        "completed_lectures": completed_lectures,
        "missed_lectures": missed_lectures,
        "study": study,
        "activities": activities,
        "events": events,
        "completed_study": completed_study,
        "missed_study": missed_study,
        "completed_activities": completed_activities,
        "missed_activities": missed_activities,
        "planned_count": len(lectures) + len(study) + len(activities) + len(events),
        "completed_count": (
            len(completed_study) + len(completed_activities) + len(completed_lectures)
        ),
        "missed_count": (
            len(missed_study) + len(missed_activities) + len(missed_lectures)
        ),
    }
