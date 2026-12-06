"""Conflict detection and free-slot suggestions for study blocks.

The planner checks three sources of occupied time:

1. the weekly lecture timetable (Monday–Friday only);
2. timed academic calendar events on the same date;
3. other planned study blocks on the same date.

Nothing in this module changes data. Rescheduling suggestions are only
*proposals*; the view requires the student's explicit approval before a new
block is created.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from django.utils import timezone

from academics.models import AcademicEvent, TimetableSession

from .models import (
    OCCUPYING_STATUSES,
    STUDY_WINDOW_END,
    STUDY_WINDOW_START,
    StudySession,
)


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _time_from_minutes(value: int) -> time:
    return time(hour=value // 60, minute=value % 60)


def _overlaps(start_a: int, end_a: int, start_b: int, end_b: int) -> bool:
    return start_a < end_b and end_a > start_b


def _conflict_label(kind: str, title: str, label: str) -> str:
    return f"{kind}: “{title}” {label}"


def annotate_conflicts(sessions):
    """Return ``{"session", "conflicts"}`` rows for a list of study blocks.

    The queries are batched across all supplied sessions so a weekly plan does
    not issue one query per block.
    """

    sessions = list(sessions)
    if not sessions:
        return []

    dates = {session.date for session in sessions}
    weekdays = {day.weekday() for day in dates if day.weekday() <= 4}

    lectures = (
        list(
            TimetableSession.objects.select_related("course", "venue").filter(
                day__in=weekdays
            )
        )
        if weekdays
        else []
    )
    events = list(
        AcademicEvent.objects.filter(
            date__in=dates,
            start_time__isnull=False,
            end_time__isnull=False,
        ).select_related("course")
    )
    other_blocks = list(
        StudySession.objects.filter(
            date__in=dates,
            status__in=OCCUPYING_STATUSES,
        ).select_related("course")
    )

    rows = []
    for session in sessions:
        items: list[dict] = []

        if (
            session.status == "planned"
            and session.date
            and session.start_time
            and session.end_time
        ):
            start = _minutes(session.start_time)
            end = _minutes(session.end_time)

            for lecture in lectures:
                if lecture.day != session.date.weekday():
                    continue
                if _overlaps(
                    start,
                    end,
                    _minutes(lecture.start_time),
                    _minutes(lecture.end_time),
                ):
                    items.append(
                        {
                            "kind": "timetable",
                            "kind_label": "Lecture",
                            "title": lecture.course.code,
                            "detail": (
                                f"{lecture.get_day_display()} "
                                f"{lecture.time_label} · {lecture.venue.name}"
                            ),
                            "label": _conflict_label(
                                "Lecture",
                                lecture.course.code,
                                f"{lecture.get_day_display()} {lecture.time_label} "
                                f"in {lecture.venue.name}",
                            ),
                        }
                    )

            for other in other_blocks:
                if other.pk == session.pk or other.date != session.date:
                    continue
                if _overlaps(
                    start,
                    end,
                    _minutes(other.start_time),
                    _minutes(other.end_time),
                ):
                    items.append(
                        {
                            "kind": "study",
                            "kind_label": "Study block",
                            "title": other.title,
                            "detail": f"{other.time_label} · {other.course.code}",
                            "label": _conflict_label(
                                "Study block", other.title, other.time_label
                            ),
                        }
                    )

            for event in events:
                if event.date != session.date:
                    continue
                if event.start_time is None or event.end_time is None:
                    continue
                if _overlaps(
                    start,
                    end,
                    _minutes(event.start_time),
                    _minutes(event.end_time),
                ):
                    items.append(
                        {
                            "kind": "event",
                            "kind_label": "Calendar event",
                            "title": event.title,
                            "detail": event.time_label,
                            "label": _conflict_label(
                                "Calendar event", event.title, event.time_label
                            ),
                        }
                    )

        rows.append({"session": session, "conflicts": items})

    return rows


def session_conflicts(session: StudySession) -> list[dict]:
    """Return the conflicts for a single study block."""

    rows = annotate_conflicts([session])
    return rows[0]["conflicts"] if rows else []


def format_conflicts(items: list[dict]) -> str:
    """Turn conflict details into one readable sentence."""

    labels = [item["label"] for item in items]
    if not labels:
        return ""
    return "This study block clashes with " + "; ".join(labels) + "."


def _busy_intervals(day: date, exclude_session: StudySession | None = None):
    """Return occupied ``(start, end, label)`` intervals for one date."""

    intervals: list[tuple[int, int, str]] = []

    if day.weekday() <= 4:
        for lecture in TimetableSession.objects.select_related("course", "venue").filter(
            day=day.weekday()
        ):
            intervals.append(
                (
                    _minutes(lecture.start_time),
                    _minutes(lecture.end_time),
                    f"{lecture.course.code} lecture",
                )
            )

    for event in AcademicEvent.objects.filter(
        date=day,
        start_time__isnull=False,
        end_time__isnull=False,
    ):
        intervals.append(
            (
                _minutes(event.start_time),
                _minutes(event.end_time),
                f"Calendar: {event.title}",
            )
        )

    planned = StudySession.objects.filter(date=day, status="planned")
    if exclude_session is not None and exclude_session.pk:
        planned = planned.exclude(pk=exclude_session.pk)
    for block in planned:
        intervals.append(
            (
                _minutes(block.start_time),
                _minutes(block.end_time),
                f"Study: {block.title}",
            )
        )

    return intervals


def _local_now(now: datetime | None) -> datetime:
    if now is None:
        return timezone.localtime()
    if timezone.is_aware(now):
        return timezone.localtime(now)
    return now


def _relative_label(offset: int) -> str:
    if offset == 0:
        return "Today"
    if offset == 1:
        return "Tomorrow"
    return f"In {offset} days"


def find_free_slots(
    session: StudySession,
    days_ahead: int = 14,
    limit: int = 5,
    now: datetime | None = None,
):
    """Suggest free study windows for a missed block.

    Each day is checked from today onwards. The missed block's original start
    time is tried first, then the rest of the 06:00–22:00 study window in
    30-minute steps. Only the first free window on each day is returned, so the
    suggestions spread across different days instead of clustering.
    """

    duration = session.duration_minutes
    if duration <= 0:
        return []

    current = _local_now(now)
    current_minutes = _minutes(current.time())
    start_day = current.date()
    original_start = _minutes(session.start_time)
    window_start = _minutes(STUDY_WINDOW_START)
    window_end = _minutes(STUDY_WINDOW_END)

    suggestions: list[dict] = []

    for offset in range(days_ahead + 1):
        day = start_day + timedelta(days=offset)
        busy = _busy_intervals(day, exclude_session=session)

        candidate_starts: list[int] = []
        if window_start <= original_start and original_start + duration <= window_end:
            candidate_starts.append(original_start)
        candidate_starts.extend(
            range(window_start, window_end - duration + 1, 30)
        )

        seen: set[int] = set()
        for start in candidate_starts:
            if start in seen:
                continue
            seen.add(start)
            end = start + duration

            if end > window_end:
                continue
            if day == start_day and start <= current_minutes:
                continue
            if day == session.date and start == original_start:
                continue
            if any(_overlaps(start, end, busy_start, busy_end) for busy_start, busy_end, _ in busy):
                continue

            same_time = start == original_start
            if same_time:
                explanation = (
                    f"{_relative_label(offset)} at the same start time as the "
                    "missed block. No lecture, calendar event or planned study "
                    "block overlaps."
                )
            else:
                explanation = (
                    f"{_relative_label(offset)} — the nearest free "
                    f"{duration}-minute window that day."
                )

            suggestions.append(
                {
                    "value": f"{day.isoformat()}|{start // 60:02d}:{start % 60:02d}",
                    "date": day,
                    "date_label": f"{day:%A, %d %b %Y}",
                    "short_date": f"{day:%a %d %b}",
                    "start_time": _time_from_minutes(start),
                    "end_time": _time_from_minutes(end),
                    "time_label": (
                        f"{_time_from_minutes(start):%H:%M}–"
                        f"{_time_from_minutes(end):%H:%M}"
                    ),
                    "relative_label": _relative_label(offset),
                    "same_time": same_time,
                    "reason": explanation,
                }
            )
            break

        if len(suggestions) >= limit:
            break

    return suggestions
