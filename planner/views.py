"""Views for the personal study planner, weekly plans and rescheduling."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from academics.models import AcademicEvent, Course, TimetableSession

from .conflicts import (
    annotate_conflicts,
    find_free_slots,
    format_conflicts,
    session_conflicts,
)
from .forms import StudySessionCreateForm, StudySessionForm
from .models import StudySession
from .services import totals, week_bounds, workload_by_course


def _parse_date(value: str | None, fallback: date) -> date:
    if value:
        try:
            return datetime.strptime(value, "%Y-%m-%d").date()
        except ValueError:
            pass
    return fallback


def _week_url(day: date) -> str:
    start, _ = week_bounds(day)
    return f"{reverse('planner:week')}?week={start.isoformat()}"


def _week_label(start: date, end: date) -> str:
    if start.month == end.month:
        return f"{start:%d}–{end:%d %B %Y}"
    if start.year == end.year:
        return f"{start:%d %b} – {end:%d %b %Y}"
    return f"{start:%d %b %Y} – {end:%d %b %Y}"


def _day_context(day: date, today: date) -> dict:
    sessions = list(
        StudySession.objects.select_related("course")
        .filter(date=day)
        .order_by("start_time")
    )
    lectures = []
    if day.weekday() <= 4:
        lectures = list(
            TimetableSession.objects.select_related("course", "venue")
            .filter(day=day.weekday())
            .order_by("start_time")
        )
    events = list(
        AcademicEvent.objects.select_related("course")
        .filter(date=day)
        .order_by("start_time", "title")
    )

    return {
        "selected_date": day,
        "selected_label": f"{day:%A, %d %B %Y}",
        "sessions": annotate_conflicts(sessions),
        "totals": totals(sessions),
        "lectures": lectures,
        "events": events,
        "previous_date": (day - timedelta(days=1)).isoformat(),
        "next_date": (day + timedelta(days=1)).isoformat(),
        "is_today": day == today,
        "week_url": _week_url(day),
    }


@login_required
def week(request):
    """Weekly study plan with workload, lectures and per-day blocks."""

    today = timezone.localdate()
    requested = _parse_date(request.GET.get("week", ""), today)
    start, end = week_bounds(requested)

    sessions = list(
        StudySession.objects.select_related("course")
        .filter(date__range=(start, end))
        .order_by("date", "start_time")
    )
    by_date: dict[date, list[StudySession]] = {}
    for session in sessions:
        by_date.setdefault(session.date, []).append(session)

    weekdays = {day.weekday() for day in by_date if day.weekday() <= 4}
    lectures = (
        list(
            TimetableSession.objects.select_related("course", "venue").filter(
                day__in=weekdays
            )
        )
        if weekdays
        else []
    )
    lectures_by_day: dict[int, list] = {}
    for lecture in lectures:
        lectures_by_day.setdefault(lecture.day, []).append(lecture)
    for items in lectures_by_day.values():
        items.sort(key=lambda item: item.start_time)

    events = list(
        AcademicEvent.objects.select_related("course").filter(
            date__range=(start, end)
        )
    )
    events_by_date: dict[date, list] = {}
    for event in events:
        events_by_date.setdefault(event.date, []).append(event)

    days = []
    for offset in range(7):
        day = start + timedelta(days=offset)
        day_sessions = by_date.get(day, [])
        days.append(
            {
                "date": day,
                "label": f"{day:%A}",
                "short_label": f"{day:%a}",
                "is_today": day == today,
                "is_weekend": day.weekday() >= 5,
                "sessions": annotate_conflicts(day_sessions),
                "session_count": len(day_sessions),
                "hours": sum(s.duration_minutes for s in day_sessions) / 60,
                "lectures": lectures_by_day.get(day.weekday(), []),
                "events": events_by_date.get(day, []),
                "day_url": reverse("planner:day", args=[day.isoformat()]),
            }
        )

    start_previous, _ = week_bounds(start - timedelta(days=7))
    start_next, _ = week_bounds(start + timedelta(days=7))
    today_start, _ = week_bounds(today)

    return render(
        request,
        "planner/week.html",
        {
            "planner_tab": "week",
            "today": today,
            "week_start": start,
            "week_end": end,
            "week_label": _week_label(start, end),
            "week_value": start.isoformat(),
            "previous_week": start_previous.isoformat(),
            "next_week": start_next.isoformat(),
            "is_current_week": start == today_start,
            "days": days,
            "totals": totals(sessions),
            "workload": workload_by_course(sessions),
            "session_count": len(sessions),
            "has_sessions": bool(sessions),
            "week_lecture_count": len(lectures),
            "week_event_count": len(events),
        },
    )


@login_required
def day(request, day: str | None = None):
    """Daily study plan, shown alongside that day's lectures and events."""

    today = timezone.localdate()
    selected = _parse_date(day or request.GET.get("date"), today)
    context = _day_context(selected, today)
    context.update(
        {
            "planner_tab": "day",
            "today": today,
        }
    )
    return render(request, "planner/day.html", context)


@login_required
def day_today(request):
    """Redirect to today's daily plan."""

    return redirect("planner:day", day=timezone.localdate().isoformat())


@login_required
def session_detail(request, pk: int):
    """Full details, status actions and reschedule history for one block."""

    session = get_object_or_404(
        StudySession.objects.select_related("course", "rescheduled_from").prefetch_related(
            "rescheduled_sessions"
        ),
        pk=pk,
    )
    context = {
        "planner_tab": "week",
        "session": session,
        "conflicts": session_conflicts(session),
        "history": session.rescheduled_sessions.all(),
        "previous_block": session.rescheduled_from,
        "week_url": _week_url(session.date),
    }
    return render(request, "planner/session_detail.html", context)


@login_required
def session_create(request):
    """Create a one-off block or a recurring weekly plan."""

    if not Course.objects.exists():
        messages.info(
            request,
            "Add at least one course before planning study time.",
        )
        return redirect("academics:course_create")

    initial = {}
    course_id = request.GET.get("course", "").strip()
    if course_id.isdigit() and Course.objects.filter(pk=course_id).exists():
        initial["course"] = course_id
    if request.GET.get("title"):
        initial["title"] = request.GET["title"]
    requested_date = _parse_date(request.GET.get("date"), None)
    if requested_date:
        initial["date"] = requested_date
    for field in ("start_time", "end_time"):
        raw = request.GET.get(field, "").strip()
        if raw:
            try:
                initial[field] = datetime.strptime(raw, "%H:%M").time()
            except ValueError:
                pass

    form = StudySessionCreateForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        first = form.save()
        created = form.saved_sessions
        if len(created) == 1:
            messages.success(
                request,
                f"Planned “{first.title}” on {first.date:%a %d %b} at "
                f"{first.time_label}.",
            )
            return redirect("planner:session_detail", pk=first.pk)

        last = created[-1]
        messages.success(
            request,
            (
                f"Created {len(created)} study blocks for {first.course.code} "
                f"from {first.date:%d %b} to {last.date:%d %b}. Each occurrence "
                "is separate, so you can complete, miss or reschedule it on its own."
            ),
        )
        return redirect(_week_url(first.date))

    return render(
        request,
        "planner/session_form.html",
        {
            "planner_tab": "add",
            "form": form,
            "is_edit": False,
            "session": None,
            "today": timezone.localdate(),
        },
    )


@login_required
def session_update(request, pk: int):
    """Edit a single planned block without changing other occurrences."""

    session = get_object_or_404(
        StudySession.objects.select_related("course"), pk=pk
    )
    if session.status != "planned":
        messages.error(
            request,
            "Only a planned block can be edited. A missed block can be "
            "rescheduled, and completed or cancelled blocks keep their history.",
        )
        return redirect("planner:session_detail", pk=session.pk)

    form = StudySessionForm(request.POST or None, instance=session)
    if request.method == "POST" and form.is_valid():
        session = form.save()
        messages.success(
            request,
            f"Updated “{session.title}” on {session.date:%a %d %b} at "
            f"{session.time_label}.",
        )
        return redirect("planner:session_detail", pk=session.pk)

    return render(
        request,
        "planner/session_form.html",
        {
            "planner_tab": "week",
            "form": form,
            "is_edit": True,
            "session": session,
            "today": timezone.localdate(),
        },
    )


@login_required
def session_delete(request, pk: int):
    """Delete a block after explicit confirmation."""

    session = get_object_or_404(
        StudySession.objects.select_related("course"), pk=pk
    )
    if request.method == "POST":
        label = f"“{session.title}” on {session.date:%a %d %b}"
        had_replacements = session.rescheduled_sessions.exists()
        session.delete()
        if had_replacements:
            messages.warning(
                request,
                f"Deleted {label}. Rescheduled copies already created from it "
                "stay in your planner.",
            )
        else:
            messages.success(request, f"Deleted {label}.")
        return redirect(_week_url(session.date))

    return render(
        request,
        "planner/session_confirm_delete.html",
        {
            "planner_tab": "week",
            "session": session,
            "title": f"Delete {session.title}?",
            "week_url": _week_url(session.date),
        },
    )


# ---------------------------------------------------------------------------
# Status actions (all POST-only)
# ---------------------------------------------------------------------------


@login_required
@require_POST
def session_complete(request, pk: int):
    session = get_object_or_404(StudySession, pk=pk)
    if session.status != "planned":
        messages.error(request, "Only a planned block can be marked complete.")
    else:
        session.status = "completed"
        session.save(update_fields=["status", "updated_at"])
        messages.success(
            request,
            (
                f"Completed “{session.title}”. This records the time you set "
                "aside — it does not mean the subject is mastered."
            ),
        )
    return redirect("planner:session_detail", pk=session.pk)


@login_required
@require_POST
def session_miss(request, pk: int):
    session = get_object_or_404(StudySession, pk=pk)
    if session.status != "planned":
        messages.error(request, "Only a planned block can be marked missed.")
    else:
        session.status = "missed"
        session.save(update_fields=["status", "updated_at"])
        messages.warning(
            request,
            (
                f"Marked “{session.title}” as missed. The original block is kept. "
                "Open it to review suggested free slots and approve a reschedule."
            ),
        )
    return redirect("planner:session_detail", pk=session.pk)


@login_required
@require_POST
def session_cancel(request, pk: int):
    session = get_object_or_404(StudySession, pk=pk)
    if session.status != "planned":
        messages.error(request, "Only a planned block can be cancelled.")
    else:
        session.status = "cancelled"
        session.save(update_fields=["status", "updated_at"])
        messages.success(request, f"Cancelled “{session.title}”.")
    return redirect("planner:session_detail", pk=session.pk)


@login_required
@require_POST
def session_reopen(request, pk: int):
    session = get_object_or_404(StudySession, pk=pk)
    if not session.can_reopen:
        messages.error(
            request,
            "This block cannot be reopened. Rescheduled blocks stay as history.",
        )
        return redirect("planner:session_detail", pk=session.pk)

    previous_status = session.status
    session.status = "planned"
    conflicts = session_conflicts(session)
    if conflicts:
        session.status = previous_status
        messages.error(
            request,
            "This block cannot be reopened because " + format_conflicts(conflicts),
        )
    else:
        session.save(update_fields=["status", "updated_at"])
        messages.success(request, f"Reopened “{session.title}” as planned.")
    return redirect("planner:session_detail", pk=session.pk)


@login_required
def session_reschedule(request, pk: int):
    """Propose free slots for a missed block and act only on approval."""

    session = get_object_or_404(
        StudySession.objects.select_related("course"), pk=pk
    )
    if session.status != "missed":
        messages.info(
            request,
            "Only a missed block can be rescheduled. Mark the block missed first.",
        )
        return redirect("planner:session_detail", pk=session.pk)

    suggestions = find_free_slots(session)

    if request.method == "POST":
        slot = request.POST.get("slot", "")
        confirmed = request.POST.get("confirm") == "on"
        note = request.POST.get("note", "").strip()[:240]
        chosen = next(
            (item for item in suggestions if item["value"] == slot),
            None,
        )

        if not suggestions:
            messages.error(
                request,
                "No free slots were found in the next 14 days. Adjust your "
                "timetable or create a one-off block from the planner.",
            )
        elif not confirmed:
            messages.error(
                request,
                "Tick the approval box before applying a reschedule. Nothing "
                "was moved.",
            )
        elif chosen is None:
            messages.error(
                request,
                "Choose one of the suggested slots. Nothing was moved.",
            )
        else:
            with transaction.atomic():
                original = StudySession.objects.select_related("course").get(
                    pk=session.pk
                )
                if original.status != "missed":
                    messages.error(
                        request,
                        "This block is no longer missed, so nothing was moved.",
                    )
                    return redirect(
                        "planner:session_detail", pk=original.pk
                    )

                replacement = StudySession.objects.create(
                    course=original.course,
                    title=original.title,
                    objective=original.objective,
                    date=chosen["date"],
                    start_time=chosen["start_time"],
                    end_time=chosen["end_time"],
                    status="planned",
                    rescheduled_from=original,
                    reschedule_note=note,
                )
                original.status = "rescheduled"
                original.save(update_fields=["status", "updated_at"])

            messages.success(
                request,
                (
                    f"Rescheduled “{replacement.title}” to "
                    f"{chosen['date_label']} at {chosen['time_label']}. The "
                    "original block is preserved as rescheduled; nothing was "
                    "moved automatically."
                ),
            )
            return redirect("planner:session_detail", pk=replacement.pk)

    return render(
        request,
        "planner/reschedule.html",
        {
            "planner_tab": "week",
            "session": session,
            "suggestions": suggestions,
            "week_url": _week_url(session.date),
            "lookahead_days": 14,
        },
    )
