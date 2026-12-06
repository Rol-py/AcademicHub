"""Views for the dashboard and the planned module placeholders."""

from __future__ import annotations

from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import render
from django.utils import timezone

from academics.models import AcademicEvent, Course, TimetableSession
from journal.forms import CaptureForm
from journal.lectures import (
    lecture_summary,
    pending_lecture_count,
    pending_lectures,
    upcoming_lectures,
)
from journal.services import dashboard_summary as journal_summary
from planner.conflicts import annotate_conflicts
from planner.models import StudySession
from planner.services import (
    totals as study_totals,
    upcoming_blocks,
    week_bounds,
    workload_by_course,
)
from tasks.services import attention_tasks, task_summary

from .navigation import MODULES
from .search import search_all


def _greeting(hour: int) -> str:
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


def _hours_label(minutes: int) -> str:
    hours = minutes / 60
    return f"{hours:.1f}".rstrip("0").rstrip(".")


@login_required
def home(request):
    """Workspace overview with live timetable and deadline data."""

    now = timezone.localtime()
    today = now.date()
    user = request.user
    week_start, week_end = week_bounds(today)

    sessions = list(
        TimetableSession.objects.select_related("course", "venue").all()
    )
    todays_sessions = [session for session in sessions if session.day == today.weekday()]
    weekly_minutes = sum(session.duration_minutes for session in sessions)
    weekly_hours = _hours_label(weekly_minutes)

    # Lecture occurrences are tracked as dated journal activities so a single
    # status change feeds today's activities, the dashboard and analytics.
    lecture_rows = upcoming_lectures(today, days=7, limit=4)
    lecture_week = lecture_summary(week_start, week_end)
    lecture_pending_count = pending_lecture_count()
    lecture_follow_up = pending_lectures(limit=5)

    deadlines = list(
        AcademicEvent.objects.select_related("course")
        .filter(date__gte=today)
        .order_by("date", "start_time", "title")[:6]
    )
    deadline_count = AcademicEvent.objects.filter(
        date__gte=today, date__lte=today + timedelta(days=14)
    ).count()
    course_count = Course.objects.count()
    lecturer_course_count = Course.objects.exclude(lecturer__isnull=True).count()

    first_today = todays_sessions[0] if todays_sessions else None
    next_deadline = deadlines[0] if deadlines else None

    # Study planner data -------------------------------------------------
    week_study = list(
        StudySession.objects.select_related("course").filter(
            date__range=(week_start, week_end)
        )
    )
    study_week = study_totals(week_study)

    study_today = list(
        StudySession.objects.select_related("course")
        .filter(date=today)
        .exclude(status__in=("cancelled", "rescheduled"))
        .order_by("start_time")
    )
    study_today_minutes = sum(
        block.duration_minutes for block in study_today
    )
    upcoming_study = list(upcoming_blocks(today, days=7, limit=5))
    next_study = upcoming_study[0] if upcoming_study else None

    study_missed_count = StudySession.objects.filter(status="missed").count()
    study_missed = list(
        StudySession.objects.select_related("course")
        .filter(status="missed")
        .order_by("-date", "-start_time")[:4]
    )

    workload_blocks = list(
        StudySession.objects.select_related("course").filter(
            date__gte=today,
            date__lte=today + timedelta(days=7),
            status="planned",
        )
    )
    study_workload = workload_by_course(workload_blocks)
    study_has_blocks = StudySession.objects.exists()

    # CR notebook, quick capture and experience journal -------------------
    journal = journal_summary(today)

    context = {
        "greeting": _greeting(now.hour),
        "display_name": user.get_short_name() or user.get_username(),
        "today": today,
        "today_sessions": todays_sessions,
        "lecture_rows": lecture_rows,
        "lecture_pending_count": lecture_pending_count,
        "lecture_follow_up": lecture_follow_up,
        "lecture_week": lecture_week,
        "weekly_hours": weekly_hours,
        "session_count": len(sessions),
        "lectures_today": len(todays_sessions),
        "first_today": first_today,
        "course_count": course_count,
        "lecturer_course_count": lecturer_course_count,
        "deadline_count": deadline_count,
        "next_deadline": next_deadline,
        "deadlines": deadlines,
        "has_timetable": bool(sessions),
        "study_today": annotate_conflicts(study_today),
        "study_today_count": len(study_today),
        "study_today_hours": study_today_minutes / 60,
        "study_next": next_study,
        "study_upcoming": annotate_conflicts(upcoming_study),
        "study_week": study_week,
        "study_missed_count": study_missed_count,
        "study_missed": study_missed,
        "study_workload": study_workload,
        "study_has_blocks": study_has_blocks,
        "study_week_start": week_start,
        "journal": journal,
        "capture_form": CaptureForm(),
        "checklist": [
            {"label": "Secure sign-in enabled", "done": True},
            {"label": "Timetable connected", "done": bool(sessions)},
            {"label": "First study block planned", "done": study_has_blocks},
            {
                "label": "Study time planned this week",
                "done": study_week["planned_sessions"] > 0,
            },
            {"label": "Calendar dates added", "done": bool(deadlines)},
            {"label": "CR notebook record added", "done": journal["cr_open_count"] > 0},
            {"label": "Capture inbox in use", "done": journal["capture_inbox_count"] > 0},
            {
                "label": "An activity outcome recorded",
                "done": journal["activity_completed_count"] > 0,
            },
            {
                "label": "First reflection written",
                "done": journal["has_reflections"],
            },
        ],
        "task_summary": task_summary(today),
        "task_attention": attention_tasks(today, limit=4),
    }
    return render(request, "dashboard/home.html", context)


@login_required
def module_placeholder(request, slug: str):
    """Render a clearly labelled 'coming soon' page for a planned module."""

    module = MODULES.get(slug)
    if module is None:
        raise Http404("Unknown module")

    return render(request, "pages/coming_soon.html", {"module": module})


@login_required
def search(request):
    """Global search across every phase of the workspace."""

    query = request.GET.get("q", "").strip()
    groups = search_all(query)
    total = sum(group["total"] for group in groups)
    return render(
        request,
        "dashboard/search.html",
        {
            "query": query,
            "groups": groups,
            "total_results": total,
        },
    )
