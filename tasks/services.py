"""Read-only task and project summaries.

Like :mod:`analytics.services`, everything here is derived from the records
themselves, so the dashboard, the calendar, the analytics page and the task list
can never disagree about how many tasks are open or overdue.
"""

from __future__ import annotations

from datetime import date, timedelta

from django.db.models import Count, Q
from django.utils import timezone

from .models import (
    TASK_OPEN_STATUSES,
    Task,
    Project,
)

#: How far ahead "upcoming" reaches.
UPCOMING_DAYS = 7


def _today(today: date | None = None) -> date:
    return today or timezone.localdate()


def task_summary(today: date | None = None) -> dict:
    """Headline task figures for the task dashboard and the main dashboard."""

    today = _today(today)
    week_start = today - timedelta(days=today.weekday())
    counts = Task.objects.aggregate(
        total=Count("id"),
        not_started=Count("id", filter=Q(status="not_started")),
        in_progress=Count("id", filter=Q(status="in_progress")),
        completed=Count("id", filter=Q(status="completed")),
        cancelled=Count("id", filter=Q(status="cancelled")),
    )
    open_tasks = Task.objects.filter(status__in=TASK_OPEN_STATUSES)
    overdue = open_tasks.filter(deadline__lt=today).count()
    due_today = open_tasks.filter(deadline=today).count()
    due_soon = open_tasks.filter(
        deadline__gt=today, deadline__lte=today + timedelta(days=UPCOMING_DAYS)
    ).count()
    completed_this_week = Task.objects.filter(
        status="completed",
        completed_at__date__gte=week_start,
    ).count()

    counts["open"] = counts["not_started"] + counts["in_progress"]
    counts["overdue"] = overdue
    counts["due_today"] = due_today
    counts["due_soon"] = due_soon
    counts["completed_this_week"] = completed_this_week
    counts["percent_complete"] = (
        round(counts["completed"] / counts["total"] * 100)
        if counts["total"]
        else 0
    )
    return counts


def project_summary() -> dict:
    """Headline project figures."""

    counts = Project.objects.aggregate(
        total=Count("id"),
        archived=Count("id", filter=Q(is_archived=True)),
        planning=Count("id", filter=Q(status="planning", is_archived=False)),
        active=Count("id", filter=Q(status="active", is_archived=False)),
        on_hold=Count("id", filter=Q(status="on_hold", is_archived=False)),
        completed=Count("id", filter=Q(status="completed", is_archived=False)),
    )
    counts["live"] = counts["planning"] + counts["active"] + counts["on_hold"]
    return counts


def attention_tasks(today: date | None = None, limit: int = 6):
    """Open tasks that need attention: overdue first, then soonest deadline."""

    today = _today(today)
    return (
        Task.objects.select_related("course", "project")
        .filter(status__in=TASK_OPEN_STATUSES)
        .filter(Q(deadline__lte=today + timedelta(days=UPCOMING_DAYS)))
        .order_by("deadline", "priority", "title")[:limit]
    )


def upcoming_tasks(today: date | None = None, days: int = UPCOMING_DAYS, limit: int = 8):
    """Open tasks with a deadline inside the coming window."""

    today = _today(today)
    return (
        Task.objects.select_related("course", "project")
        .filter(
            status__in=TASK_OPEN_STATUSES,
            deadline__gte=today,
            deadline__lte=today + timedelta(days=days),
        )
        .order_by("deadline", "priority", "title")[:limit]
    )


def overdue_tasks(today: date | None = None, limit: int = 8):
    today = _today(today)
    return (
        Task.objects.select_related("course", "project")
        .filter(status__in=TASK_OPEN_STATUSES, deadline__lt=today)
        .order_by("deadline", "priority", "title")[:limit]
    )


def tasks_due_between(start: date, end: date):
    """Open tasks with a deadline inside an inclusive date range.

    Used by the academic calendar so task deadlines appear alongside CATs and
    assignment deadlines without being copied into ``AcademicEvent``.
    """

    return (
        Task.objects.select_related("course", "project")
        .filter(
            status__in=TASK_OPEN_STATUSES,
            deadline__gte=start,
            deadline__lte=end,
        )
        .order_by("deadline", "priority", "title")
    )


def completion_metrics(start: date, end: date) -> dict:
    """Task and project metrics for one analytics window.

    ``completed`` counts tasks whose ``completed_at`` falls inside the window;
    ``created`` counts tasks created in the window; ``overdue_open`` is the
    number of still-open tasks whose deadline has already passed.
    """

    today = timezone.localdate()
    completed = Task.objects.filter(
        status="completed", completed_at__date__range=(start, end)
    ).count()
    created = Task.objects.filter(created_at__date__range=(start, end)).count()
    deadline_in_window = Task.objects.filter(deadline__range=(start, end)).count()
    open_in_window = Task.objects.filter(
        status__in=TASK_OPEN_STATUSES, deadline__range=(start, end)
    ).count()
    overdue_open = Task.objects.filter(
        status__in=TASK_OPEN_STATUSES, deadline__lt=today
    ).count()
    projects_active = Project.objects.filter(
        status="active", is_archived=False
    ).count()
    projects_completed = Project.objects.filter(
        status="completed", is_archived=False
    ).count()
    return {
        "completed": completed,
        "created": created,
        "deadline_in_window": deadline_in_window,
        "open_in_window": open_in_window,
        "overdue_open": overdue_open,
        "projects_active": projects_active,
        "projects_completed": projects_completed,
    }
