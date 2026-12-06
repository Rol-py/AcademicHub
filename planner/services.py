"""Read-only summaries shared by planner pages and the dashboard."""

from __future__ import annotations

from datetime import date, timedelta

from .models import COMMITTED_STATUSES, StudySession


def totals(sessions) -> dict:
    """Return planned, completed, remaining and missed figures for blocks."""

    sessions = list(sessions)
    committed = [s for s in sessions if s.status in COMMITTED_STATUSES]
    planned_minutes = sum(s.duration_minutes for s in committed)
    completed_minutes = sum(
        s.duration_minutes for s in committed if s.status == "completed"
    )
    remaining_minutes = sum(
        s.duration_minutes for s in committed if s.status == "planned"
    )
    missed_minutes = sum(
        s.duration_minutes for s in committed if s.status == "missed"
    )

    return {
        "session_count": len(sessions),
        "planned_sessions": len(committed),
        "planned_minutes": planned_minutes,
        "completed_minutes": completed_minutes,
        "remaining_minutes": remaining_minutes,
        "missed_minutes": missed_minutes,
        "planned_hours": planned_minutes / 60,
        "completed_hours": completed_minutes / 60,
        "remaining_hours": remaining_minutes / 60,
        "missed_hours": missed_minutes / 60,
        "completed_count": sum(1 for s in committed if s.status == "completed"),
        "remaining_count": sum(1 for s in committed if s.status == "planned"),
        "missed_count": sum(1 for s in committed if s.status == "missed"),
        "completion_percent": (
            round(completed_minutes / planned_minutes * 100)
            if planned_minutes
            else 0
        ),
    }


def workload_by_course(sessions) -> list[dict]:
    """Group committed study time by course and add bar widths."""

    rows: dict[int, dict] = {}
    for session in sessions:
        if session.status not in COMMITTED_STATUSES:
            continue
        row = rows.setdefault(
            session.course_id,
            {
                "course": session.course,
                "planned_minutes": 0,
                "completed_minutes": 0,
                "missed_minutes": 0,
                "session_count": 0,
            },
        )
        row["planned_minutes"] += session.duration_minutes
        row["session_count"] += 1
        if session.status == "completed":
            row["completed_minutes"] += session.duration_minutes
        elif session.status == "missed":
            row["missed_minutes"] += session.duration_minutes

    result = list(rows.values())
    largest = max((row["planned_minutes"] for row in result), default=0)
    for row in result:
        row["planned_hours"] = row["planned_minutes"] / 60
        row["completed_hours"] = row["completed_minutes"] / 60
        row["missed_hours"] = row["missed_minutes"] / 60
        row["percent"] = (
            round(row["completed_minutes"] / row["planned_minutes"] * 100)
            if row["planned_minutes"]
            else 0
        )
        row["bar_percent"] = (
            round(row["planned_minutes"] / largest * 100) if largest else 0
        )

    return sorted(result, key=lambda row: (-row["planned_minutes"], row["course"].code))


def week_bounds(day: date) -> tuple[date, date]:
    """Return the Monday and Sunday around *day*."""

    start = day - timedelta(days=day.weekday())
    return start, start + timedelta(days=6)


def upcoming_blocks(today: date, days: int = 7, limit: int = 5):
    """Return planned blocks from today through the coming week."""

    end = today + timedelta(days=days)
    return (
        StudySession.objects.select_related("course")
        .filter(date__gte=today, date__lte=end, status="planned")
        .order_by("date", "start_time")[:limit]
    )
