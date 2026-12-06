"""Views for academic management, the timetable, calendar and Excel import."""

from __future__ import annotations

import calendar as calendar_module
from datetime import date, datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, ProtectedError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .forms import (
    AcademicEventForm,
    CourseForm,
    LecturerForm,
    TimetableSessionForm,
    VenueForm,
)
from .grid import build_week_layout
from .importers import (
    ImportCommitError,
    apply_import,
    build_sample_workbook,
    parse_timetable_workbook,
    rows_from_payload,
)
from .models import (
    EVENT_TYPE_CHOICES,
    AcademicEvent,
    Course,
    Lecturer,
    TimetableSession,
    Venue,
)

IMPORT_SESSION_KEY = "timetable_import"


# ---------------------------------------------------------------------------
# Timetable
# ---------------------------------------------------------------------------


@login_required
def timetable(request):
    """Full weekly timetable with filters and manual-entry shortcuts."""

    sessions = TimetableSession.objects.select_related("course", "venue")
    courses = Course.objects.annotate(session_count=Count("sessions")).order_by("code")

    selected_course = None
    course_id = request.GET.get("course", "").strip()
    if course_id:
        selected_course = Course.objects.filter(pk=course_id).first() if course_id.isdigit() else None
        if selected_course:
            sessions = sessions.filter(course=selected_course)

    sessions = list(sessions)
    today = timezone.localdate()
    layout = build_week_layout(sessions, today=today)
    total_minutes = sum(session.duration_minutes for session in sessions)
    today_sessions = [session for session in sessions if session.day == today.weekday()]

    context = {
        "layout": layout,
        "days": layout["days"],
        "time_slots": layout["time_slots"],
        "grid_height": layout["grid_height"],
        "px_per_hour": layout["px_per_hour"],
        "courses": courses,
        "selected_course": selected_course,
        "session_count": len(sessions),
        "total_hours": total_minutes / 60,
        "today_sessions": today_sessions,
        "today": today,
        "has_sessions": bool(sessions),
        "has_any_sessions": TimetableSession.objects.exists(),
    }
    return render(request, "academics/timetable.html", context)


@login_required
def session_create(request):
    if not Course.objects.exists() or not Venue.objects.exists():
        messages.info(
            request,
            "Add at least one course and venue before creating a timetable session.",
        )
        return redirect("academics:timetable")

    form = TimetableSessionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        session = form.save()
        messages.success(
            request,
            f"Added {session.course.code} on {session.get_day_display()} at {session.time_label}.",
        )
        return redirect("academics:timetable")

    return render(
        request,
        "academics/session_form.html",
        {"form": form, "is_edit": False},
    )


@login_required
def session_update(request, pk: int):
    session = get_object_or_404(
        TimetableSession.objects.select_related("course", "venue"), pk=pk
    )
    form = TimetableSessionForm(request.POST or None, instance=session)
    if request.method == "POST" and form.is_valid():
        session = form.save()
        messages.success(
            request,
            f"Updated {session.course.code} on {session.get_day_display()}.",
        )
        return redirect("academics:timetable")

    return render(
        request,
        "academics/session_form.html",
        {"form": form, "session": session, "is_edit": True},
    )


@login_required
def session_delete(request, pk: int):
    session = get_object_or_404(
        TimetableSession.objects.select_related("course", "venue"), pk=pk
    )
    if request.method == "POST":
        label = f"{session.course.code} on {session.get_day_display()} at {session.time_label}"
        session.delete()
        messages.success(request, f"Removed {label}.")
        return redirect("academics:timetable")

    return render(
        request,
        "academics/confirm_delete.html",
        {
            "object": session,
            "title": "Remove timetable session?",
            "message": (
                f"{session.course.code} will be removed from "
                f"{session.get_day_display()} {session.time_label}. "
                "The course and venue records stay in your workspace."
            ),
            "cancel_url": "academics:timetable",
        },
    )


# ---------------------------------------------------------------------------
# Excel import
# ---------------------------------------------------------------------------


def _preview_context(payload: dict) -> dict:
    warnings = payload.get("warnings", [])
    return {
        "preview": payload,
        "rows": payload.get("rows", []),
        "errors": payload.get("errors", []),
        "warnings": warnings,
        "collisions": payload.get("collisions", []),
        "is_valid": bool(payload.get("rows")) and not payload.get("errors"),
    }


@login_required
def import_upload(request):
    if request.method == "POST":
        upload = request.FILES.get("workbook")
        if upload is None:
            messages.error(request, "Choose an .xlsx workbook to import.")
            return render(request, "academics/import_upload.html")
        preview = parse_timetable_workbook(upload)
        request.session[IMPORT_SESSION_KEY] = preview.to_payload()
        return redirect("academics:import_preview")

    if request.session.get(IMPORT_SESSION_KEY):
        request.session.pop(IMPORT_SESSION_KEY, None)
    return render(request, "academics/import_upload.html")


@login_required
def import_preview(request):
    payload = request.session.get(IMPORT_SESSION_KEY)
    if not payload:
        messages.info(request, "Upload a workbook to see its preview first.")
        return redirect("academics:import_upload")

    if request.method == "POST":
        if payload.get("errors"):
            messages.error(request, "Fix the workbook errors before importing.")
            return redirect("academics:import_preview")

        mode = request.POST.get("mode", "")
        acknowledge = request.POST.get("confirm_replace") == "on"

        if mode not in {"merge", "replace"}:
            messages.error(request, "Choose Merge or Replace before importing.")
            return redirect("academics:import_preview")
        if mode == "replace" and not acknowledge:
            messages.error(
                request,
                "Tick the confirmation box to replace your existing timetable.",
            )
            return redirect("academics:import_preview")

        rows = rows_from_payload(payload)
        try:
            result = apply_import(
                rows, mode=mode, acknowledge_replace=acknowledge
            )
        except ImportCommitError as exc:
            for error in exc.errors:
                messages.error(request, error)
            messages.error(
                request,
                "Nothing was saved. Your existing timetable is unchanged.",
            )
            return redirect("academics:import_preview")

        request.session.pop(IMPORT_SESSION_KEY, None)
        summary = f"Imported {result['created']} session"
        summary += "" if result["created"] == 1 else "s"
        if result["skipped"]:
            summary += f"; skipped {result['skipped']} already-present session"
            summary += "" if result["skipped"] == 1 else "s"
        messages.success(request, summary + ".")
        return redirect("academics:timetable")

    return render(request, "academics/import_preview.html", _preview_context(payload))


@login_required
def import_cancel(request):
    if request.method == "POST":
        request.session.pop(IMPORT_SESSION_KEY, None)
        messages.info(request, "Import cancelled. Nothing was saved.")
    return redirect("academics:import_upload")


@login_required
def sample_template(request):
    content = build_sample_workbook()
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = (
        'attachment; filename="academic-hub-timetable-template.xlsx"'
    )
    return response


# ---------------------------------------------------------------------------
# Courses
# ---------------------------------------------------------------------------


@login_required
def course_list(request):
    query = request.GET.get("q", "").strip()
    lecturer_id = request.GET.get("lecturer", "").strip()

    courses = Course.objects.select_related("lecturer").annotate(
        session_count=Count("sessions", distinct=True),
        event_count=Count("events", distinct=True),
    )
    if query:
        courses = courses.filter(code__icontains=query) | courses.filter(
            name__icontains=query
        )
    if lecturer_id.isdigit():
        courses = courses.filter(lecturer_id=lecturer_id)
    courses = courses.order_by("code")

    return render(
        request,
        "academics/course_list.html",
        {
            "courses": courses,
            "lecturers": Lecturer.objects.order_by("name"),
            "query": query,
            "selected_lecturer": lecturer_id,
        },
    )


@login_required
def course_create(request):
    form = CourseForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        course = form.save()
        messages.success(request, f"Added {course.code} — {course.name}.")
        return redirect("academics:course_list")
    return render(
        request,
        "academics/course_form.html",
        {"form": form, "is_edit": False},
    )


@login_required
def course_update(request, pk: int):
    course = get_object_or_404(Course, pk=pk)
    form = CourseForm(request.POST or None, instance=course)
    if request.method == "POST" and form.is_valid():
        course = form.save()
        messages.success(request, f"Updated {course.code}.")
        return redirect("academics:course_list")
    return render(
        request,
        "academics/course_form.html",
        {"form": form, "course": course, "is_edit": True},
    )


@login_required
def course_delete(request, pk: int):
    course = get_object_or_404(Course, pk=pk)
    if request.method == "POST":
        try:
            course.delete()
        except ProtectedError:
            if course.sessions.exists():
                messages.error(
                    request,
                    f"{course.code} still has timetable sessions. Remove those sessions first.",
                )
            elif course.study_sessions.exists():
                messages.error(
                    request,
                    f"{course.code} still has study planner blocks. Remove those blocks first.",
                )
            else:
                messages.error(
                    request,
                    f"{course.code} is still referenced by academic records.",
                )
            return redirect("academics:course_list")
        messages.success(request, f"Deleted {course.code}.")
        return redirect("academics:course_list")

    return render(
        request,
        "academics/confirm_delete.html",
        {
            "object": course,
            "title": f"Delete {course.code}?",
            "message": (
                "The course will be removed from your workspace. "
                "Courses with timetable sessions cannot be deleted until those "
                "sessions are removed."
            ),
            "cancel_url": "academics:course_list",
        },
    )


# ---------------------------------------------------------------------------
# Lecturers
# ---------------------------------------------------------------------------


@login_required
def lecturer_list(request):
    query = request.GET.get("q", "").strip()
    lecturers = Lecturer.objects.annotate(course_count=Count("courses"))
    if query:
        lecturers = lecturers.filter(name__icontains=query) | lecturers.filter(
            department__icontains=query
        )
    return render(
        request,
        "academics/lecturer_list.html",
        {"lecturers": lecturers.order_by("name"), "query": query},
    )


@login_required
def lecturer_create(request):
    form = LecturerForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        lecturer = form.save()
        messages.success(request, f"Added {lecturer.name}.")
        return redirect("academics:lecturer_list")
    return render(
        request,
        "academics/lecturer_form.html",
        {"form": form, "is_edit": False},
    )


@login_required
def lecturer_update(request, pk: int):
    lecturer = get_object_or_404(Lecturer, pk=pk)
    form = LecturerForm(request.POST or None, instance=lecturer)
    if request.method == "POST" and form.is_valid():
        lecturer = form.save()
        messages.success(request, f"Updated {lecturer.name}.")
        return redirect("academics:lecturer_list")
    return render(
        request,
        "academics/lecturer_form.html",
        {"form": form, "lecturer": lecturer, "is_edit": True},
    )


@login_required
def lecturer_delete(request, pk: int):
    lecturer = get_object_or_404(Lecturer, pk=pk)
    if request.method == "POST":
        name = lecturer.name
        lecturer.delete()
        messages.success(request, f"Deleted {name}. Courses are now unassigned.")
        return redirect("academics:lecturer_list")

    return render(
        request,
        "academics/confirm_delete.html",
        {
            "object": lecturer,
            "title": f"Delete {lecturer.name}?",
            "message": (
                "The lecturer will be removed. Any assigned courses will stay, "
                "with no lecturer selected."
            ),
            "cancel_url": "academics:lecturer_list",
        },
    )


# ---------------------------------------------------------------------------
# Venues
# ---------------------------------------------------------------------------


@login_required
def venue_list(request):
    query = request.GET.get("q", "").strip()
    venues = Venue.objects.annotate(session_count=Count("sessions"))
    if query:
        venues = venues.filter(name__icontains=query) | venues.filter(
            building__icontains=query
        )
    return render(
        request,
        "academics/venue_list.html",
        {"venues": venues.order_by("name"), "query": query},
    )


@login_required
def venue_create(request):
    form = VenueForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        venue = form.save()
        messages.success(request, f"Added {venue.name}.")
        return redirect("academics:venue_list")
    return render(
        request,
        "academics/venue_form.html",
        {"form": form, "is_edit": False},
    )


@login_required
def venue_update(request, pk: int):
    venue = get_object_or_404(Venue, pk=pk)
    form = VenueForm(request.POST or None, instance=venue)
    if request.method == "POST" and form.is_valid():
        venue = form.save()
        messages.success(request, f"Updated {venue.name}.")
        return redirect("academics:venue_list")
    return render(
        request,
        "academics/venue_form.html",
        {"form": form, "venue": venue, "is_edit": True},
    )


@login_required
def venue_delete(request, pk: int):
    venue = get_object_or_404(Venue, pk=pk)
    if request.method == "POST":
        try:
            venue.delete()
        except ProtectedError:
            messages.error(
                request,
                f"{venue.name} is used by timetable sessions. Remove those sessions first.",
            )
            return redirect("academics:venue_list")
        messages.success(request, f"Deleted {venue.name}.")
        return redirect("academics:venue_list")

    return render(
        request,
        "academics/confirm_delete.html",
        {
            "object": venue,
            "title": f"Delete {venue.name}?",
            "message": (
                "The venue will be removed. Venues used by timetable sessions "
                "cannot be deleted until those sessions are removed."
            ),
            "cancel_url": "academics:venue_list",
        },
    )


# ---------------------------------------------------------------------------
# Academic calendar
# ---------------------------------------------------------------------------


def _month_shift(year: int, month: int, offset: int) -> tuple[int, int]:
    index = (year * 12 + (month - 1)) + offset
    return index // 12, index % 12 + 1


def _parse_month(value: str, fallback: date) -> tuple[int, int]:
    if value:
        try:
            parsed = datetime.strptime(value, "%Y-%m")
            return parsed.year, parsed.month
        except ValueError:
            pass
    return fallback.year, fallback.month


@login_required
def academic_calendar(request):
    today = timezone.localdate()
    year, month = _parse_month(request.GET.get("month", ""), today)
    type_filter = request.GET.get("type", "").strip()

    events = AcademicEvent.objects.select_related("course")
    if type_filter in dict(EVENT_TYPE_CHOICES):
        events = events.filter(event_type=type_filter)
    else:
        type_filter = ""

    month_events = events.filter(date__year=year, date__month=month)
    by_date: dict[date, list[AcademicEvent]] = {}
    for event in month_events:
        by_date.setdefault(event.date, []).append(event)

    raw_weeks = calendar_module.Calendar(firstweekday=0).monthdatescalendar(year, month)

    # Task deadlines are shown alongside events. They are not copied into
    # ``AcademicEvent`` — the calendar just reads the tasks that already exist.
    task_deadlines: dict[date, list] = {}
    grid_start = raw_weeks[0][0]
    grid_end = raw_weeks[-1][-1]
    if not type_filter:
        from tasks.services import tasks_due_between

        for task in tasks_due_between(grid_start, grid_end):
            task_deadlines.setdefault(task.deadline, []).append(task)
    weeks = [
        [
            {
                "date": day,
                "in_month": day.month == month,
                "is_today": day == today,
                "events": by_date.get(day, []),
                "tasks": task_deadlines.get(day, []),
            }
            for day in week
        ]
        for week in raw_weeks
    ]

    upcoming = (
        AcademicEvent.objects.select_related("course")
        .filter(date__gte=today)
        .order_by("date", "start_time", "title")
    )
    if type_filter:
        upcoming = upcoming.filter(event_type=type_filter)

    upcoming_task_deadlines = []
    if not type_filter:
        from tasks.services import tasks_due_between

        upcoming_task_deadlines = list(
            tasks_due_between(today, today + timedelta(days=30))[:5]
        )

    previous_year, previous_month = _month_shift(year, month, -1)
    next_year, next_month = _month_shift(year, month, 1)
    month_label = date(year, month, 1).strftime("%B %Y")
    type_query = f"&type={type_filter}" if type_filter else ""

    return render(
        request,
        "academics/calendar.html",
        {
            "weeks": weeks,
            "month_label": month_label,
            "month_value": f"{year:04d}-{month:02d}",
            "previous_month": f"{previous_year:04d}-{previous_month:02d}",
            "next_month": f"{next_year:04d}-{next_month:02d}",
            "type_query": type_query,
            "event_types": EVENT_TYPE_CHOICES,
            "selected_type": type_filter,
            "upcoming_events": upcoming[:6],
            "upcoming_task_deadlines": upcoming_task_deadlines,
            "month_event_count": month_events.count(),
            "today": today,
        },
    )


@login_required
def event_create(request):
    initial = {}
    requested_date = request.GET.get("date", "")
    if requested_date:
        try:
            initial["date"] = datetime.strptime(requested_date, "%Y-%m-%d").date()
        except ValueError:
            pass
    course_id = request.GET.get("course", "")
    if course_id.isdigit():
        initial["course"] = course_id

    form = AcademicEventForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        event = form.save()
        messages.success(request, f"Added {event.title} on {event.date:%d %b %Y}.")
        return redirect(
            reverse("academics:calendar") + f"?month={event.date:%Y-%m}"
        )
    return render(
        request,
        "academics/event_form.html",
        {"form": form, "is_edit": False},
    )


@login_required
def event_update(request, pk: int):
    event = get_object_or_404(AcademicEvent, pk=pk)
    form = AcademicEventForm(request.POST or None, instance=event)
    if request.method == "POST" and form.is_valid():
        event = form.save()
        messages.success(request, f"Updated {event.title}.")
        return redirect(
            reverse("academics:calendar") + f"?month={event.date:%Y-%m}"
        )
    return render(
        request,
        "academics/event_form.html",
        {"form": form, "event": event, "is_edit": True},
    )


@login_required
def event_delete(request, pk: int):
    event = get_object_or_404(AcademicEvent, pk=pk)
    if request.method == "POST":
        title = event.title
        event.delete()
        messages.success(request, f"Deleted {title}.")
        return redirect("academics:calendar")

    return render(
        request,
        "academics/confirm_delete.html",
        {
            "object": event,
            "title": f"Delete “{event.title}”?",
            "message": "The calendar event will be permanently removed.",
            "cancel_url": "academics:calendar",
        },
    )
