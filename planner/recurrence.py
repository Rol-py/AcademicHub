"""Helpers for expanding weekly study plans into dated occurrences."""

from __future__ import annotations

from datetime import date, timedelta

from .models import STUDY_DAY_CHOICES

#: A weekly plan may not generate more than this many blocks in one action.
MAX_RECURRENCE_SESSIONS = 200

#: A weekly plan may not run for more than this many days.
MAX_RECURRENCE_DAYS = 366

DAY_LABELS = dict(STUDY_DAY_CHOICES)


def build_recurrence_dates(
    start_date: date,
    weekdays,
    until: date,
) -> list[date]:
    """Return every date from *start_date* to *until* on the chosen weekdays."""

    selected = {int(weekday) for weekday in weekdays}
    if not selected or until < start_date:
        return []

    dates: list[date] = []
    current = start_date
    while current <= until:
        if current.weekday() in selected:
            dates.append(current)
        current += timedelta(days=1)
    return dates


def recurrence_label(weekdays) -> str:
    """Return 'Every Mon, Wed and Fri' for display."""

    selected = sorted({int(weekday) for weekday in weekdays})
    if not selected:
        return "No repeat days"
    labels = [DAY_LABELS[value][:3] for value in selected if value in DAY_LABELS]
    if len(labels) == 1:
        joined = labels[0]
    elif len(labels) == 2:
        joined = f"{labels[0]} and {labels[1]}"
    else:
        joined = ", ".join(labels[:-1]) + f" and {labels[-1]}"
    return f"Every {joined}"
