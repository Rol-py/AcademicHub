"""Weekly timetable geometry.

The grid is calculated in Python so the template stays declarative. Each block
receives a top offset, a height, and an overlap lane. Overlapping sessions are
placed side by side instead of hiding one another.
"""

from __future__ import annotations

from datetime import date, time, timedelta

from .models import DAY_CHOICES, GRID_END, GRID_START

PX_PER_HOUR = 64
GAP_PX = 4


def _minutes(value: time) -> float:
    return (
        value.hour * 60
        + value.minute
        + value.second / 60
        + value.microsecond / 60_000_000
    )


def _fmt(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _layout_overlaps(items: list) -> None:
    """Assign ``lane`` and ``lanes`` attributes to sessions in one day.

    Sessions are grouped into connected overlap clusters. Within a cluster each
    session takes the first lane that is free at its start time; the cluster's
    total lane count becomes the width shared by its blocks.
    """

    clusters: list[list] = []
    current: list = []
    cluster_end: float | None = None

    for session in items:
        start = _minutes(session.start_time)
        end = _minutes(session.end_time)
        if cluster_end is not None and start >= cluster_end:
            clusters.append(current)
            current = []
            cluster_end = None
        current.append(session)
        cluster_end = end if cluster_end is None else max(cluster_end, end)

    if current:
        clusters.append(current)

    for cluster in clusters:
        lane_ends: list[int] = []
        for session in cluster:
            start = _minutes(session.start_time)
            assigned = None
            for index, lane_end in enumerate(lane_ends):
                if start >= lane_end:
                    lane_ends[index] = _minutes(session.end_time)
                    assigned = index
                    break
            if assigned is None:
                assigned = len(lane_ends)
                lane_ends.append(_minutes(session.end_time))
            session.lane = assigned
        total_lanes = len(lane_ends)
        for session in cluster:
            session.lanes = total_lanes


def build_week_layout(sessions, today: date | None = None):
    """Return the Monday–Friday grid with positioned session blocks."""

    today = today or date.today()
    start_label = _minutes(GRID_START)
    grid_minutes = _minutes(GRID_END) - start_label

    by_day: dict[int, list] = {value: [] for value, _ in DAY_CHOICES}
    for session in sessions:
        if session.day in by_day:
            by_day[session.day].append(session)

    for items in by_day.values():
        items.sort(key=lambda item: (item.start_time, item.end_time, item.course.code))
        _layout_overlaps(items)

    days = []
    for value, label in DAY_CHOICES:
        blocks = []
        for session in by_day[value]:
            top = (_minutes(session.start_time) - start_label) * PX_PER_HOUR / 60
            raw_height = session.duration_minutes * PX_PER_HOUR / 60
            blocks.append(
                {
                    "session": session,
                    "top": _fmt(top),
                    "height": _fmt(max(raw_height - GAP_PX, 20)),
                    "lane": getattr(session, "lane", 0),
                    "lanes": getattr(session, "lanes", 1),
                    "is_now": False,
                }
            )
        days.append(
            {
                "value": value,
                "label": label,
                "short": label[:3],
                "is_today": today.weekday() == value,
                "blocks": blocks,
            }
        )

    # Mark live sessions using the caller's local clock.
    now_time = None
    try:
        from django.utils import timezone

        local_now = timezone.localtime()
        if local_now.date() == today and today.weekday() < 5:
            now_time = local_now.time()
    except Exception:  # pragma: no cover - defensive for non-Django callers
        now_time = None

    if now_time is not None:
        for day in days:
            for block in day["blocks"]:
                session = block["session"]
                block["is_now"] = session.start_time <= now_time < session.end_time

    return {
        "days": days,
        "time_slots": [
            {
                "label": f"{hour:02d}:00",
                "top": _fmt((hour * 60 - start_label) * PX_PER_HOUR / 60),
                "is_last": hour == GRID_END.hour,
            }
            for hour in range(GRID_START.hour, GRID_END.hour + 1)
        ],
        "grid_height": _fmt(grid_minutes * PX_PER_HOUR / 60),
        "px_per_hour": PX_PER_HOUR,
        "grid_start": f"{GRID_START:%H:%M}",
        "grid_end": f"{GRID_END:%H:%M}",
    }


def week_dates(today: date) -> list[date]:
    """Return Monday–Friday dates for the week containing *today*."""
    monday = today - timedelta(days=today.weekday())
    return [monday + timedelta(days=offset) for offset in range(5)]
