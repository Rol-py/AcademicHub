"""Turn timetable, planner, calendar and journal records into reminders.

This module is pure planning: it decides *which* reminders should exist and
*when* they should fire, and returns them as :class:`ReminderCandidate` objects.
It never touches the network and never writes to the database, which keeps it
easy to test and keeps delivery concerns in :mod:`notifications.services`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.utils import timezone

from academics.models import AcademicEvent, TimetableSession
from journal.models import ACTIVITY_OPEN_STATUSES, CR_ACTIVE_STATUSES, Activity, CRNote
from planner.models import StudySession
from tasks.models import TASK_OPEN_STATUSES, Task

from .models import (
    CATEGORY_ASSIGNMENT,
    CATEGORY_CR_FOLLOWUP,
    CATEGORY_EVENING_REVIEW,
    CATEGORY_EXAM,
    CATEGORY_LECTURE,
    CATEGORY_MORNING_BRIEFING,
    CATEGORY_PERSONAL_TASK,
    CATEGORY_STUDY,
    NotificationPreference,
)


@dataclass
class ReminderCandidate:
    """A reminder the scheduler believes should exist."""

    category: str
    title: str
    body: str
    url: str
    dedupe_key: str
    source_type: str
    source_id: int | None
    fire_at: datetime


def _combine(day: date, at: time, tz) -> datetime:
    """Return an aware datetime for *day*/*at* interpreted in *tz*."""

    return timezone.make_aware(datetime.combine(day, at), tz)


def _event_fire_time(event: AcademicEvent, lead_hours: int, tz) -> datetime:
    if event.start_time:
        base = _combine(event.date, event.start_time, tz)
    elif event.event_type in {"assignment", "deadline"}:
        base = _combine(event.date, time(23, 59), tz)
    else:
        base = _combine(event.date, time(9, 0), tz)
    return base - timedelta(hours=lead_hours)


def _dates_between(start: date, end: date):
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


def _lecture_candidates(pref, window_start, window_end, tz) -> list[ReminderCandidate]:
    if not pref.lecture_reminders:
        return []
    lead = timedelta(minutes=pref.lecture_lead_minutes)
    sessions = list(TimetableSession.objects.select_related("course", "venue"))
    candidates = []
    for day in _dates_between(window_start.date(), window_end.date()):
        for session in sessions:
            if session.day != day.weekday():
                continue
            fire_at = _combine(day, session.start_time, tz) - lead
            if not window_start <= fire_at <= window_end:
                continue
            location = session.venue.name if session.venue else "your venue"
            when = session.start_time.strftime("%H:%M")
            candidates.append(
                ReminderCandidate(
                    category=CATEGORY_LECTURE,
                    title=f"{session.course.code} starts at {when}",
                    body=(
                        f"{session.course.name} at {location}. "
                        f"Starts in {pref.lecture_lead_minutes} minute(s)."
                    ),
                    url=f"/timetable/{session.pk}/edit/",
                    dedupe_key=f"lecture:{session.pk}:{day.isoformat()}:{pref.lecture_lead_minutes}",
                    source_type="timetable_session",
                    source_id=session.pk,
                    fire_at=fire_at,
                )
            )
    return candidates


def _study_candidates(pref, window_start, window_end, tz) -> list[ReminderCandidate]:
    if not pref.study_reminders:
        return []
    lead = timedelta(minutes=pref.study_lead_minutes)
    blocks = StudySession.objects.select_related("course").filter(
        status="planned",
        date__gte=window_start.date() - timedelta(days=1),
        date__lte=window_end.date() + timedelta(days=1),
    )
    candidates = []
    for block in blocks:
        fire_at = _combine(block.date, block.start_time, tz) - lead
        if not window_start <= fire_at <= window_end:
            continue
        candidates.append(
            ReminderCandidate(
                category=CATEGORY_STUDY,
                title=f"Study block: {block.title}",
                body=(
                    f"{block.course.code} at {block.start_time.strftime('%H:%M')}. "
                    f"Starts in {pref.study_lead_minutes} minute(s)."
                ),
                url=f"/planner/{block.pk}/",
                dedupe_key=f"study:{block.pk}:{pref.study_lead_minutes}",
                source_type="study_session",
                source_id=block.pk,
                fire_at=fire_at,
            )
        )
    return candidates


def _event_candidates(pref, window_start, window_end, tz) -> list[ReminderCandidate]:
    events = AcademicEvent.objects.select_related("course").filter(
        date__gte=window_start.date() - timedelta(days=3),
        date__lte=window_end.date() + timedelta(days=3),
    )
    candidates = []
    for event in events:
        if event.event_type in {"assignment", "deadline"}:
            if not pref.assignment_reminders:
                continue
            category = CATEGORY_ASSIGNMENT
            lead_hours = pref.assignment_lead_hours
        elif event.event_type in {"cat", "test", "exam"}:
            if not pref.exam_reminders:
                continue
            category = CATEGORY_EXAM
            lead_hours = pref.exam_lead_hours
        else:
            continue

        fire_at = _event_fire_time(event, lead_hours, tz)
        if not window_start <= fire_at <= window_end:
            continue
        course = f" ({event.course.code})" if event.course else ""
        candidates.append(
            ReminderCandidate(
                category=category,
                title=f"{event.type_label}: {event.title}{course}",
                body=(
                    f"Due {event.date:%a %d %b %Y} {event.time_label}. "
                    f"Reminder set {lead_hours} hour(s) ahead."
                ),
                url=f"/calendar/{event.pk}/edit/",
                dedupe_key=f"event:{event.pk}:{lead_hours}",
                source_type="academic_event",
                source_id=event.pk,
                fire_at=fire_at,
            )
        )
    return candidates


def _cr_candidates(pref, window_start, window_end, tz) -> list[ReminderCandidate]:
    if not pref.cr_followup_reminders:
        return []
    lead = timedelta(days=pref.cr_followup_lead_days)
    notes = CRNote.objects.select_related("course").filter(
        status__in=CR_ACTIVE_STATUSES,
        follow_up_date__isnull=False,
        follow_up_date__gte=window_start.date() - timedelta(days=7),
        follow_up_date__lte=window_end.date() + timedelta(days=7),
    )
    candidates = []
    for note in notes:
        fire_at = _combine(note.follow_up_date, time(9, 0), tz) - lead
        if not window_start <= fire_at <= window_end:
            continue
        course = f" ({note.course.code})" if note.course else ""
        candidates.append(
            ReminderCandidate(
                category=CATEGORY_CR_FOLLOWUP,
                title=f"CR follow-up: {note.title}{course}",
                body=f"Follow-up due {note.follow_up_date:%a %d %b %Y}. Priority: {note.priority_label}.",
                url=f"/notebook/{note.pk}/",
                dedupe_key=f"cr:{note.pk}:{note.follow_up_date.isoformat()}",
                source_type="cr_note",
                source_id=note.pk,
                fire_at=fire_at,
            )
        )
    return candidates


def _personal_task_candidates(pref, window_start, window_end, tz) -> list[ReminderCandidate]:
    if not pref.personal_task_reminders:
        return []
    lead = timedelta(minutes=pref.personal_task_lead_minutes)
    tasks = Activity.objects.select_related("course").filter(
        activity_type="personal_task",
        status__in=ACTIVITY_OPEN_STATUSES,
        date__gte=window_start.date() - timedelta(days=1),
        date__lte=window_end.date() + timedelta(days=1),
    )
    candidates = []
    for task in tasks:
        if task.start_time:
            fire_at = _combine(task.date, task.start_time, tz) - lead
        else:
            fire_at = _combine(task.date, time(8, 0), tz)
        if not window_start <= fire_at <= window_end:
            continue
        candidates.append(
            ReminderCandidate(
                category=CATEGORY_PERSONAL_TASK,
                title=f"Task: {task.title}",
                body=f"Scheduled {task.date:%a %d %b %Y} {task.time_label}.",
                url=f"/journal/{task.pk}/",
                dedupe_key=f"task:{task.pk}",
                source_type="activity",
                source_id=task.pk,
                fire_at=fire_at,
            )
        )
    return candidates


def _task_candidates(pref, window_start, window_end, tz) -> list[ReminderCandidate]:
    """Reminders for open tasks in the dedicated Tasks model.

    This reuses the personal-task toggle and lead time, so no extra preference is
    needed. A reminder fires before the deadline time, or at 08:00 on the
    deadline day when the task has no time.
    """

    if not pref.personal_task_reminders:
        return []
    lead = timedelta(minutes=pref.personal_task_lead_minutes)
    tasks = Task.objects.select_related("course", "project").filter(
        status__in=TASK_OPEN_STATUSES,
        deadline__isnull=False,
        deadline__gte=window_start.date() - timedelta(days=1),
        deadline__lte=window_end.date() + timedelta(days=1),
    )
    candidates = []
    for task in tasks:
        if task.deadline_time:
            fire_at = _combine(task.deadline, task.deadline_time, tz) - lead
        else:
            fire_at = _combine(task.deadline, time(8, 0), tz)
        if not window_start <= fire_at <= window_end:
            continue
        course = f" ({task.course.code})" if task.course else ""
        candidates.append(
            ReminderCandidate(
                category=CATEGORY_PERSONAL_TASK,
                title=f"Task due: {task.title}{course}",
                body=(
                    f"{task.priority_label} priority · due "
                    f"{task.deadline:%a %d %b %Y}."
                ),
                url=f"/tasks/{task.pk}/",
                dedupe_key=f"task-deadline:{task.pk}",
                source_type="task",
                source_id=task.pk,
                fire_at=fire_at,
            )
        )
    return candidates


def _briefing_body(user, day: date, tz) -> str:
    lectures = [
        session
        for session in TimetableSession.objects.select_related("course", "venue")
        if session.day == day.weekday()
    ]
    blocks = list(
        StudySession.objects.select_related("course").filter(date=day, status="planned")
    )
    events = list(
        AcademicEvent.objects.select_related("course")
        .filter(date=day)
        .order_by("start_time", "title")
    )
    follow_ups = list(
        CRNote.objects.select_related("course").filter(
            status__in=CR_ACTIVE_STATUSES, follow_up_date=day
        )
    )
    tasks = list(
        Activity.objects.filter(
            activity_type="personal_task", status__in=ACTIVITY_OPEN_STATUSES, date=day
        )
    )
    due_tasks = Task.objects.filter(
        status__in=TASK_OPEN_STATUSES, deadline=day
    ).count()

    parts = []
    if lectures:
        first = lectures[0]
        parts.append(
            f"{len(lectures)} lecture(s), first {first.course.code} at "
            f"{first.start_time.strftime('%H:%M')}"
        )
    if blocks:
        parts.append(f"{len(blocks)} study block(s)")
    if events:
        parts.append(f"{len(events)} calendar item(s)")
    if follow_ups:
        parts.append(f"{len(follow_ups)} CR follow-up(s)")
    if tasks:
        parts.append(f"{len(tasks)} personal task(s)")
    if due_tasks:
        parts.append(f"{due_tasks} task(s) due")
    if not parts:
        return "Nothing is scheduled today. A good day to get ahead."
    return "Today: " + ", ".join(parts) + "."


def _briefing_candidates(pref, user, window_start, window_end, tz) -> list[ReminderCandidate]:
    if not pref.morning_briefing:
        return []
    candidates = []
    for day in _dates_between(window_start.date(), window_end.date()):
        fire_at = _combine(day, pref.morning_briefing_time, tz)
        if not window_start <= fire_at <= window_end:
            continue
        candidates.append(
            ReminderCandidate(
                category=CATEGORY_MORNING_BRIEFING,
                title=f"Morning briefing — {day:%A %d %b}",
                body=_briefing_body(user, day, tz),
                url="/",
                dedupe_key=f"briefing:{user.pk}:{day.isoformat()}",
                source_type="briefing",
                source_id=None,
                fire_at=fire_at,
            )
        )
    return candidates


def _evening_body(user, day: date) -> str:
    activities = Activity.objects.filter(date=day).exclude(status="rescheduled")
    completed = activities.filter(status="completed").count()
    missed = activities.filter(status="missed").count()
    study_done = StudySession.objects.filter(date=day, status="completed").count()
    open_tasks = Activity.objects.filter(
        activity_type="personal_task", status__in=ACTIVITY_OPEN_STATUSES
    ).count()
    open_real_tasks = Task.objects.filter(status__in=TASK_OPEN_STATUSES).count()
    parts = [
        f"{completed} activity(ies) completed",
        f"{missed} missed",
        f"{study_done} study block(s) finished",
    ]
    if open_tasks:
        parts.append(f"{open_tasks} open journal task(s)")
    if open_real_tasks:
        parts.append(f"{open_real_tasks} open task(s)")
    return "Today's review: " + ", ".join(parts) + "."


def _evening_candidates(pref, user, window_start, window_end, tz) -> list[ReminderCandidate]:
    if not pref.evening_review:
        return []
    candidates = []
    for day in _dates_between(window_start.date(), window_end.date()):
        fire_at = _combine(day, pref.evening_review_time, tz)
        if not window_start <= fire_at <= window_end:
            continue
        candidates.append(
            ReminderCandidate(
                category=CATEGORY_EVENING_REVIEW,
                title=f"Evening review — {day:%A %d %b}",
                body=_evening_body(user, day),
                url="/journal/",
                dedupe_key=f"review:{user.pk}:{day.isoformat()}",
                source_type="review",
                source_id=None,
                fire_at=fire_at,
            )
        )
    return candidates


def collect_candidates(pref, user, now: datetime, window_start: datetime, window_end: datetime) -> list[ReminderCandidate]:
    """Return every reminder candidate for one user inside the window."""

    tz = pref.tzinfo()
    candidates: list[ReminderCandidate] = []
    candidates += _lecture_candidates(pref, window_start, window_end, tz)
    candidates += _study_candidates(pref, window_start, window_end, tz)
    candidates += _event_candidates(pref, window_start, window_end, tz)
    candidates += _cr_candidates(pref, window_start, window_end, tz)
    candidates += _personal_task_candidates(pref, window_start, window_end, tz)
    candidates += _task_candidates(pref, window_start, window_end, tz)
    candidates += _briefing_candidates(pref, user, window_start, window_end, tz)
    candidates += _evening_candidates(pref, user, window_start, window_end, tz)

    # Respect quiet hours by deferring a reminder to the end of the quiet
    # window instead of dropping it. The dedupe key is unchanged, so the
    # reminder is never created twice.
    for candidate in candidates:
        if pref.is_within_quiet_hours(candidate.fire_at):
            candidate.fire_at = pref.quiet_hours_end_at(candidate.fire_at)
    return candidates


def window(now: datetime | None = None) -> tuple[datetime, datetime]:
    """Return the (start, end) window the scheduler looks at."""

    now = now or timezone.now()
    grace = timedelta(hours=float(getattr(settings, "NOTIFICATION_GRACE_HOURS", 2)))
    horizon = timedelta(hours=float(getattr(settings, "NOTIFICATION_LOOKAHEAD_HOURS", 26)))
    return now - grace, now + horizon


def default_preference(user) -> NotificationPreference:
    return NotificationPreference.for_user(user)
