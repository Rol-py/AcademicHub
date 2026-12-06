"""Views for the CR notebook, quick capture and experience journal."""

from __future__ import annotations

from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from academics.models import AcademicEvent, TimetableSession
from planner.models import StudySession

from .forms import (
    ActivityForm,
    ActivityRescheduleForm,
    CRNoteForm,
    CaptureForm,
    ReflectionForm,
)
from .models import (
    ACTIVITY_STATUS_CHOICES,
    ACTIVITY_TYPE_CHOICES,
    CAPTURE_CATEGORY_CHOICES,
    CAPTURE_STATUS_CHOICES,
    CR_ACTIVE_STATUSES,
    CR_CATEGORY_CHOICES,
    CR_PRIORITY_CHOICES,
    CR_STATUS_CHOICES,
    REFLECTION_FIELDS,
    Activity,
    ActivityStatusChange,
    CRNote,
    Capture,
)
from .services import log_creation, record_status

#: Allowed status transitions for the direct status buttons.
ALLOWED_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "in_progress": {"planned"},
    "completed": {"planned", "in_progress"},
    "missed": {"planned", "in_progress"},
    "cancelled": {"planned", "in_progress"},
    "planned": {"completed", "missed", "cancelled"},
}


def _parse_date(value: str | None):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _int_or_none(value: str | None):
    if value and str(value).isdigit():
        return int(value)
    return None


def _next_url(request, fallback: str) -> str:
    """Return a safe local redirect target supplied by a form."""

    candidate = request.POST.get("next") or request.GET.get("next") or ""
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return fallback


def _event_activity_type(event: AcademicEvent) -> str:
    if event.event_type in {"assignment", "deadline"}:
        return "assignment"
    if event.event_type in {"cat", "test", "exam"}:
        return "university_event"
    return "other"


def _reflection_filter() -> Q:
    query = Q()
    for field in REFLECTION_FIELDS:
        query |= ~Q(**{field: ""})
    return query


# ---------------------------------------------------------------------------
# CR Notebook
# ---------------------------------------------------------------------------


@login_required
def notebook_list(request):
    """All class-representative records with search and status filters."""

    today = timezone.localdate()
    notes = CRNote.objects.select_related("course", "lecturer")

    query = request.GET.get("q", "").strip()
    selected_status = request.GET.get("status", "").strip()
    selected_priority = request.GET.get("priority", "").strip()
    selected_category = request.GET.get("category", "").strip()

    if selected_status in dict(CR_STATUS_CHOICES):
        notes = notes.filter(status=selected_status)
    else:
        selected_status = ""
    if selected_priority in dict(CR_PRIORITY_CHOICES):
        notes = notes.filter(priority=selected_priority)
    else:
        selected_priority = ""
    if selected_category in dict(CR_CATEGORY_CHOICES):
        notes = notes.filter(category=selected_category)
    else:
        selected_category = ""

    if query:
        notes = notes.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(course__code__icontains=query)
            | Q(course__name__icontains=query)
            | Q(lecturer__name__icontains=query)
        )

    active = CRNote.objects.filter(status__in=CR_ACTIVE_STATUSES)
    context = {
        "journal_tab": "notebook",
        "notes": notes,
        "query": query,
        "selected_status": selected_status,
        "selected_priority": selected_priority,
        "selected_category": selected_category,
        "status_choices": CR_STATUS_CHOICES,
        "priority_choices": CR_PRIORITY_CHOICES,
        "category_choices": CR_CATEGORY_CHOICES,
        "total_count": CRNote.objects.count(),
        "active_count": active.count(),
        "overdue_count": active.filter(follow_up_date__lt=today).count(),
        "due_soon_count": active.filter(
            follow_up_date__gte=today,
            follow_up_date__lte=today + timedelta(days=7),
        ).count(),
        "resolved_count": CRNote.objects.filter(
            status__in=("resolved", "archived")
        ).count(),
        "today": today,
    }
    return render(request, "journal/notebook_list.html", context)


@login_required
def notebook_detail(request, pk: int):
    note = get_object_or_404(
        CRNote.objects.select_related("course", "lecturer"), pk=pk
    )
    return render(
        request,
        "journal/notebook_detail.html",
        {
            "journal_tab": "notebook",
            "note": note,
            "status_choices": CR_STATUS_CHOICES,
        },
    )


@login_required
def notebook_create(request):
    form = CRNoteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        note = form.save()
        messages.success(request, f"Saved CR notebook record “{note.title}”.")
        return redirect("journal:notebook_detail", pk=note.pk)

    return render(
        request,
        "journal/notebook_form.html",
        {
            "journal_tab": "notebook",
            "form": form,
            "is_edit": False,
            "note": None,
        },
    )


@login_required
def notebook_update(request, pk: int):
    note = get_object_or_404(CRNote, pk=pk)
    form = CRNoteForm(request.POST or None, instance=note)
    if request.method == "POST" and form.is_valid():
        note = form.save()
        messages.success(request, f"Updated “{note.title}”.")
        return redirect("journal:notebook_detail", pk=note.pk)

    return render(
        request,
        "journal/notebook_form.html",
        {
            "journal_tab": "notebook",
            "form": form,
            "is_edit": True,
            "note": note,
        },
    )


@login_required
def notebook_delete(request, pk: int):
    note = get_object_or_404(CRNote, pk=pk)
    if request.method == "POST":
        title = note.title
        note.delete()
        messages.success(request, f"Deleted CR notebook record “{title}”.")
        return redirect("journal:notebook_list")

    return render(
        request,
        "journal/confirm_delete.html",
        {
            "journal_tab": "notebook",
            "object": note,
            "title": f"Delete “{note.title}”?",
            "message": (
                "This removes the class-representative record, including its "
                "follow-up date and description."
            ),
            "cancel_url": reverse("journal:notebook_detail", args=[note.pk]),
            "cancel_label": "Keep the record",
        },
    )


@login_required
@require_POST
def notebook_status(request, pk: int, status: str):
    note = get_object_or_404(CRNote, pk=pk)
    if status not in dict(CR_STATUS_CHOICES):
        messages.error(request, "That status is not valid for a CR notebook record.")
    elif note.status == status:
        messages.info(request, f"“{note.title}” is already {note.get_status_display().lower()}.")
    else:
        note.status = status
        note.save(update_fields=["status", "updated_at"])
        messages.success(
            request,
            f"“{note.title}” is now {note.get_status_display().lower()}.",
        )
    return redirect(
        _next_url(request, reverse("journal:notebook_detail", args=[note.pk]))
    )


# ---------------------------------------------------------------------------
# Quick Capture
# ---------------------------------------------------------------------------


@login_required
def capture_list(request):
    """The capture inbox plus organised and archived notes."""

    captures = Capture.objects.all()

    query = request.GET.get("q", "").strip()
    selected_status = request.GET.get("status", "").strip()
    selected_category = request.GET.get("category", "").strip()

    if selected_status in dict(CAPTURE_STATUS_CHOICES):
        captures = captures.filter(status=selected_status)
    else:
        selected_status = ""
    if selected_category in dict(CAPTURE_CATEGORY_CHOICES):
        captures = captures.filter(category=selected_category)
    else:
        selected_category = ""
    if query:
        captures = captures.filter(content__icontains=query)

    context = {
        "journal_tab": "capture",
        "captures": captures,
        "query": query,
        "selected_status": selected_status,
        "selected_category": selected_category,
        "status_choices": CAPTURE_STATUS_CHOICES,
        "category_choices": CAPTURE_CATEGORY_CHOICES,
        "total_count": Capture.objects.count(),
        "inbox_count": Capture.objects.filter(status="inbox").count(),
        "organised_count": Capture.objects.filter(status="organised").count(),
        "archived_count": Capture.objects.filter(status="archived").count(),
        "capture_form": CaptureForm(),
    }
    return render(request, "journal/capture_list.html", context)


@login_required
def capture_create(request):
    form = CaptureForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        capture = form.save()
        messages.success(request, "Captured. It is waiting in your inbox.")
        return redirect("journal:capture_list")

    return render(
        request,
        "journal/capture_form.html",
        {
            "journal_tab": "capture",
            "form": form,
            "is_edit": False,
            "capture": None,
        },
    )


@login_required
@require_POST
def capture_quick(request):
    """One-field capture endpoint used by the dashboard and mobile shortcut."""

    fallback = reverse("journal:capture_list")
    target = _next_url(request, fallback)
    data = request.POST.copy()
    if not data.get("category"):
        data["category"] = "idea"
    form = CaptureForm(data)
    if form.is_valid():
        form.save()
        messages.success(request, "Captured. Sort it whenever you are ready.")
    else:
        errors = " ".join(
            error for field_errors in form.errors.values() for error in field_errors
        )
        messages.error(request, errors or "Write something before capturing.")
    return redirect(target)


@login_required
def capture_update(request, pk: int):
    capture = get_object_or_404(Capture, pk=pk)
    form = CaptureForm(request.POST or None, instance=capture)
    if request.method == "POST" and form.is_valid():
        capture = form.save()
        messages.success(request, "Capture updated.")
        return redirect("journal:capture_list")

    return render(
        request,
        "journal/capture_form.html",
        {
            "journal_tab": "capture",
            "form": form,
            "is_edit": True,
            "capture": capture,
        },
    )


@login_required
def capture_delete(request, pk: int):
    capture = get_object_or_404(Capture, pk=pk)
    if request.method == "POST":
        capture.delete()
        messages.success(request, "Capture deleted.")
        return redirect("journal:capture_list")

    return render(
        request,
        "journal/confirm_delete.html",
        {
            "journal_tab": "capture",
            "object": capture,
            "title": "Delete this capture?",
            "message": "The captured note will be permanently removed.",
            "cancel_url": reverse("journal:capture_list"),
            "cancel_label": "Keep the capture",
        },
    )


@login_required
@require_POST
def capture_status(request, pk: int, status: str):
    capture = get_object_or_404(Capture, pk=pk)
    fallback = reverse("journal:capture_list")
    if status not in dict(CAPTURE_STATUS_CHOICES):
        messages.error(request, "That status is not valid for a capture.")
    elif capture.status == status:
        messages.info(request, f"This capture is already {capture.get_status_display().lower()}.")
    else:
        capture.status = status
        update_fields = ["status", "updated_at", "organised_at"]
        if status == "organised":
            capture.organised_at = capture.organised_at or timezone.now()
        elif status == "inbox":
            capture.organised_at = None
        capture.save(update_fields=update_fields)
        messages.success(
            request,
            f"Capture moved to {capture.get_status_display().lower()}.",
        )
    return redirect(_next_url(request, fallback))


# ---------------------------------------------------------------------------
# Experience journal
# ---------------------------------------------------------------------------


@login_required
def activity_list(request):
    """All activities, with status, type, reflection and history filters."""

    activities = Activity.objects.select_related("course", "rescheduled_from")

    query = request.GET.get("q", "").strip()
    selected_status = request.GET.get("status", "").strip()
    selected_type = request.GET.get("type", "").strip()
    selected_reflection = request.GET.get("reflection", "").strip()

    if selected_status in dict(ACTIVITY_STATUS_CHOICES):
        activities = activities.filter(status=selected_status)
    else:
        selected_status = ""
    if selected_type in dict(ACTIVITY_TYPE_CHOICES):
        activities = activities.filter(activity_type=selected_type)
    else:
        selected_type = ""
    if selected_reflection == "with":
        activities = activities.filter(_reflection_filter())
    elif selected_reflection == "without":
        activities = activities.exclude(_reflection_filter())
    else:
        selected_reflection = ""
    if query:
        activities = activities.filter(
            Q(title__icontains=query)
            | Q(location__icontains=query)
            | Q(course__code__icontains=query)
            | Q(course__name__icontains=query)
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
    reflection_count = Activity.objects.filter(_reflection_filter()).count()

    context = {
        "journal_tab": "journal",
        "activities": activities,
        "query": query,
        "selected_status": selected_status,
        "selected_type": selected_type,
        "selected_reflection": selected_reflection,
        "status_choices": ACTIVITY_STATUS_CHOICES,
        "type_choices": ACTIVITY_TYPE_CHOICES,
        "counts": counts,
        "reflection_count": reflection_count,
        "historical_count": counts["missed"] + counts["rescheduled"],
        "today": timezone.localdate(),
    }
    return render(request, "journal/activity_list.html", context)


@login_required
def activity_detail(request, pk: int):
    activity = get_object_or_404(
        Activity.objects.select_related(
            "course",
            "rescheduled_from",
            "timetable_session",
            "timetable_session__course",
            "academic_event",
            "study_session",
            "study_session__course",
        ).prefetch_related("status_changes", "rescheduled_activities"),
        pk=pk,
    )
    return render(
        request,
        "journal/activity_detail.html",
        {
            "journal_tab": "journal",
            "activity": activity,
            "reflection_entries": activity.reflection_entries,
            "status_changes": activity.status_changes.all(),
            "replacements": activity.rescheduled_activities.all(),
            "status_choices": ACTIVITY_STATUS_CHOICES,
        },
    )


def _activity_initial_from_request(request) -> tuple[dict, str | None]:
    """Build create-form values from a calendar or planner link."""

    initial: dict = {}
    source_label = None

    timetable_id = _int_or_none(request.GET.get("timetable_session"))
    study_id = _int_or_none(request.GET.get("study_session"))
    event_id = _int_or_none(request.GET.get("academic_event"))

    if timetable_id:
        lecture = (
            TimetableSession.objects.select_related("course", "venue")
            .filter(pk=timetable_id)
            .first()
        )
        if lecture:
            requested = _parse_date(request.GET.get("date"))
            if requested is None:
                today = timezone.localdate()
                requested = today + timedelta(days=(lecture.day - today.weekday()) % 7)
            initial.update(
                {
                    "title": f"{lecture.course.code} — {lecture.course.name}",
                    "activity_type": "lecture",
                    "course": lecture.course_id,
                    "date": requested,
                    "start_time": lecture.start_time,
                    "end_time": lecture.end_time,
                    "location": lecture.venue.name,
                    "timetable_session": lecture.pk,
                }
            )
            source_label = (
                f"Timetable lecture · {lecture.course.code} · "
                f"{lecture.get_day_display()} {lecture.time_label}"
            )

    if study_id:
        block = (
            StudySession.objects.select_related("course").filter(pk=study_id).first()
        )
        if block:
            initial.update(
                {
                    "title": block.title,
                    "activity_type": "study_session",
                    "course": block.course_id,
                    "date": block.date,
                    "start_time": block.start_time,
                    "end_time": block.end_time,
                    "location": "",
                    "study_session": block.pk,
                }
            )
            source_label = f"Study block · {block.course.code} · {block.date:%d %b}"

    if event_id:
        event = (
            AcademicEvent.objects.select_related("course")
            .filter(pk=event_id)
            .first()
        )
        if event:
            initial.update(
                {
                    "title": event.title,
                    "activity_type": _event_activity_type(event),
                    "course": event.course_id,
                    "date": event.date,
                    "start_time": event.start_time,
                    "end_time": event.end_time,
                    "location": event.location,
                    "academic_event": event.pk,
                }
            )
            source_label = f"Calendar event · {event.title} · {event.date:%d %b}"

    requested_date = _parse_date(request.GET.get("date"))
    if requested_date and "date" not in initial:
        initial["date"] = requested_date
    requested_type = request.GET.get("type", "").strip()
    if requested_type in dict(ACTIVITY_TYPE_CHOICES) and "activity_type" not in initial:
        initial["activity_type"] = requested_type
    requested_title = request.GET.get("title", "").strip()
    if requested_title and "title" not in initial:
        initial["title"] = requested_title

    return initial, source_label


@login_required
def activity_create(request):
    initial, source_label = _activity_initial_from_request(request)
    form = ActivityForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        activity = form.save(commit=False)
        activity.status = "planned"
        activity.save()
        log_creation(activity)
        messages.success(
            request,
            (
                f"Recorded “{activity.title}” as planned. Mark it completed when "
                "it happens; a reflection remains optional."
            ),
        )
        return redirect("journal:activity_detail", pk=activity.pk)

    return render(
        request,
        "journal/activity_form.html",
        {
            "journal_tab": "journal",
            "form": form,
            "is_edit": False,
            "activity": None,
            "source_label": source_label,
        },
    )


@login_required
def activity_update(request, pk: int):
    activity = get_object_or_404(Activity, pk=pk)
    if activity.status == "rescheduled":
        messages.info(
            request,
            "A rescheduled record is kept as history. Edit the replacement "
            "activity instead.",
        )
        return redirect("journal:activity_detail", pk=activity.pk)

    form = ActivityForm(request.POST or None, instance=activity)
    if request.method == "POST" and form.is_valid():
        activity = form.save()
        messages.success(request, f"Updated “{activity.title}”.")
        return redirect("journal:activity_detail", pk=activity.pk)

    return render(
        request,
        "journal/activity_form.html",
        {
            "journal_tab": "journal",
            "form": form,
            "is_edit": True,
            "activity": activity,
            "source_label": None,
        },
    )


@login_required
def activity_delete(request, pk: int):
    activity = get_object_or_404(Activity, pk=pk)
    if request.method == "POST":
        if activity.is_historical and request.POST.get("confirm_history") != "on":
            messages.error(
                request,
                "This is a missed or rescheduled record. Tick the history "
                "acknowledgement before deleting it.",
            )
        else:
            title = activity.title
            activity.delete()
            messages.success(request, f"Deleted activity “{title}”.")
            return redirect("journal:activity_list")

    return render(
        request,
        "journal/confirm_delete.html",
        {
            "journal_tab": "journal",
            "object": activity,
            "title": f"Delete “{activity.title}”?",
            "message": (
                "The activity and its status history will be permanently removed. "
                "Missed and rescheduled records are usually best kept."
            ),
            "cancel_url": reverse("journal:activity_detail", args=[activity.pk]),
            "cancel_label": "Keep the activity",
            "require_history_confirmation": activity.is_historical,
        },
    )


@login_required
@require_POST
def activity_status(request, pk: int, status: str):
    activity = get_object_or_404(Activity, pk=pk)
    fallback = reverse("journal:activity_detail", args=[activity.pk])

    if status == "rescheduled":
        messages.error(
            request,
            "Use the reschedule form so a new date and history entry are recorded.",
        )
        return redirect(_next_url(request, fallback))

    if status not in dict(ACTIVITY_STATUS_CHOICES):
        messages.error(request, "That activity status is not valid.")
        return redirect(_next_url(request, fallback))

    allowed_from = ALLOWED_STATUS_TRANSITIONS.get(status, set())
    if activity.status not in allowed_from:
        messages.error(
            request,
            (
                f"“{activity.title}” cannot move from "
                f"{activity.get_status_display().lower()} to "
                f"{dict(ACTIVITY_STATUS_CHOICES).get(status, status).lower()}."
            ),
        )
        return redirect(_next_url(request, fallback))

    record_status(activity, status)
    detail = {
        "in_progress": "Started",
        "completed": (
            "Marked complete. This does not require a reflection; you can add "
            "one now or later."
        ),
        "missed": "Marked missed. The record stays in your history.",
        "cancelled": "Cancelled. The record stays in your history.",
        "planned": "Reopened as planned.",
    }[status]
    if status == "completed":
        messages.success(request, f"“{activity.title}”: {detail}")
    elif status == "missed":
        messages.warning(request, f"“{activity.title}”: {detail}")
    else:
        messages.success(request, f"“{activity.title}” — {detail}")
    return redirect(_next_url(request, fallback))


@login_required
def activity_reflect(request, pk: int):
    activity = get_object_or_404(Activity, pk=pk)
    form = ReflectionForm(request.POST or None, instance=activity)
    if request.method == "POST" and form.is_valid():
        activity = form.save(commit=False)
        activity.reflection_updated_at = (
            timezone.now() if activity.has_reflection else None
        )
        activity.save(
            update_fields=[
                *REFLECTION_FIELDS,
                "reflection_updated_at",
                "updated_at",
            ]
        )
        if activity.has_reflection:
            messages.success(
                request,
                "Reflection saved. Completing an activity and reflecting on it "
                "remain separate records.",
            )
        else:
            messages.info(request, "Reflection cleared.")
        return redirect("journal:activity_detail", pk=activity.pk)

    return render(
        request,
        "journal/activity_reflect.html",
        {
            "journal_tab": "journal",
            "activity": activity,
            "form": form,
            "reflection_entries": activity.reflection_entries,
        },
    )


@login_required
def activity_reschedule(request, pk: int):
    activity = get_object_or_404(
        Activity.objects.select_related("course"), pk=pk
    )
    if not activity.can_reschedule:
        messages.info(
            request,
            "Only a planned or missed activity can be rescheduled. Rescheduled "
            "records stay as history.",
        )
        return redirect("journal:activity_detail", pk=activity.pk)

    form = ActivityRescheduleForm(request.POST or None, activity=activity)
    if request.method == "POST" and form.is_valid():
        new_date = form.cleaned_data["new_date"]
        note = form.cleaned_data.get("note", "").strip()[:240]
        with transaction.atomic():
            original = Activity.objects.select_for_update().get(pk=activity.pk)
            if not original.can_reschedule:
                messages.error(
                    request,
                    "This activity changed while you were rescheduling, so "
                    "nothing was moved.",
                )
                return redirect("journal:activity_detail", pk=original.pk)

            previous_status = original.status
            replacement = Activity.objects.create(
                title=original.title,
                activity_type=original.activity_type,
                course=original.course,
                date=new_date,
                start_time=original.start_time,
                end_time=original.end_time,
                location=original.location,
                status="planned",
                rescheduled_from=original,
                timetable_session=original.timetable_session,
                academic_event=original.academic_event,
                study_session=original.study_session,
            )
            log_creation(
                replacement,
                note=f"Created as a rescheduled replacement for {original.date:%d %b %Y}.",
            )

            original.status = "rescheduled"
            original.completed_at = None
            original.rescheduled_to = new_date
            original.reschedule_note = note
            original.save(
                update_fields=[
                    "status",
                    "completed_at",
                    "rescheduled_to",
                    "reschedule_note",
                    "updated_at",
                ]
            )
            ActivityStatusChange.objects.create(
                activity=original,
                from_status=previous_status,
                to_status="rescheduled",
                note=note or f"Rescheduled to {new_date:%d %b %Y}.",
            )

        messages.success(
            request,
            (
                f"Rescheduled “{replacement.title}” to {new_date:%A, %d %b %Y}. "
                "The original record is preserved as rescheduled."
            ),
        )
        return redirect("journal:activity_detail", pk=replacement.pk)

    return render(
        request,
        "journal/activity_reschedule.html",
        {
            "journal_tab": "journal",
            "activity": activity,
            "form": form,
        },
    )
