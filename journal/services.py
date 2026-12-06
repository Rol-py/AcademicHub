"""Shared read helpers and the audited activity status transition."""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

from .models import (
    ACTIVITY_STATUS_CHOICES,
    CR_ACTIVE_STATUSES,
    REFLECTION_FIELDS,
    Activity,
    ActivityStatusChange,
    CRNote,
    Capture,
)

ACTIVITY_STATUSES = tuple(value for value, _ in ACTIVITY_STATUS_CHOICES)


def log_creation(activity: Activity, note: str = "Activity created.") -> ActivityStatusChange:
    """Write the first history entry for a newly created activity."""

    return ActivityStatusChange.objects.create(
        activity=activity,
        from_status="",
        to_status=activity.status,
        note=note,
    )


def create_activity(**kwargs) -> Activity:
    """Create an activity and record its first history entry."""

    activity = Activity.objects.create(**kwargs)
    log_creation(activity)
    return activity


def record_status(activity: Activity, to_status: str, note: str = "") -> ActivityStatusChange:
    """Save a new status and append a status-history entry.

    The caller is responsible for validating that the transition is allowed.
    """

    previous = activity.status
    update_fields = ["status", "updated_at", "completed_at"]
    activity.status = to_status
    if to_status == "completed":
        if activity.completed_at is None:
            activity.completed_at = timezone.now()
    else:
        activity.completed_at = None
    activity.save(update_fields=update_fields)
    return ActivityStatusChange.objects.create(
        activity=activity,
        from_status=previous,
        to_status=to_status,
        note=note[:240],
    )


def dashboard_summary(today=None) -> dict:
    """Return the Phase 4 figures shown on the dashboard."""

    today = today or timezone.localdate()
    soon = today + timedelta(days=14)

    active_cr = CRNote.objects.filter(status__in=CR_ACTIVE_STATUSES)
    cr_follow_ups = list(
        active_cr.filter(follow_up_date__isnull=False, follow_up_date__lte=soon)
        .select_related("course", "lecturer")
        .order_by("follow_up_date", "priority", "-date")[:6]
    )

    capture_inbox_count = Capture.objects.filter(status="inbox").count()
    recent_captures = list(
        Capture.objects.filter(status="inbox").order_by("-created_at")[:5]
    )

    counts = Activity.objects.aggregate(
        total=Count("id"),
        planned=Count("id", filter=Q(status="planned")),
        in_progress=Count("id", filter=Q(status="in_progress")),
        completed=Count("id", filter=Q(status="completed")),
        missed=Count("id", filter=Q(status="missed")),
        rescheduled=Count("id", filter=Q(status="rescheduled")),
        cancelled=Count("id", filter=Q(status="cancelled")),
    )

    reflection_filter = Q()
    for field in REFLECTION_FIELDS:
        reflection_filter |= ~Q(**{field: ""})

    reflections = Activity.objects.filter(reflection_filter)
    reflection_count = reflections.count()
    recent_reflections = list(
        reflections.select_related("course").order_by(
            "-reflection_updated_at", "-date"
        )[:4]
    )

    activity_today = list(
        Activity.objects.select_related("course")
        .filter(date=today)
        .exclude(status="rescheduled")
        .order_by("start_time", "title")
    )
    activity_upcoming = list(
        Activity.objects.select_related("course")
        .filter(date__gt=today, status__in=("planned", "in_progress"))
        .order_by("date", "start_time", "title")[:5]
    )
    activity_attention = list(
        Activity.objects.select_related("course")
        .filter(status__in=("missed", "rescheduled"))
        .order_by("-date", "title")[:4]
    )

    return {
        "capture_inbox_count": capture_inbox_count,
        "recent_captures": recent_captures,
        "cr_open_count": active_cr.count(),
        "cr_overdue_count": active_cr.filter(follow_up_date__lt=today).count(),
        "cr_due_count": active_cr.filter(
            follow_up_date__gte=today, follow_up_date__lte=soon
        ).count(),
        "cr_follow_ups": cr_follow_ups,
        "activity_counts": counts,
        "activity_total": counts["total"],
        "activity_completed_count": counts["completed"],
        "activity_missed_count": counts["missed"],
        "activity_rescheduled_count": counts["rescheduled"],
        "activity_reflection_count": reflection_count,
        "activity_today": activity_today,
        "activity_upcoming": activity_upcoming,
        "activity_attention": activity_attention,
        "recent_reflections": recent_reflections,
        "has_activities": counts["total"] > 0,
        "has_reflections": reflection_count > 0,
    }
