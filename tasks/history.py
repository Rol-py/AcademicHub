"""Small write helpers that keep the task history honest.

A task keeps its current status, but the status changes and the completion date
are recorded separately so a completed or cancelled task never quietly loses the
path it took.
"""

from __future__ import annotations

from django.utils import timezone

from .models import TASK_STATUS_CHOICES, Task, TaskStatusChange

VALID_STATUSES = dict(TASK_STATUS_CHOICES)


def log_creation(task: Task, note: str = "") -> TaskStatusChange:
    """Record the moment a task entered its initial status."""

    return TaskStatusChange.objects.create(
        task=task,
        from_status="",
        to_status=task.status,
        note=note or "Task created.",
    )


def record_status(task: Task, to_status: str, note: str = "") -> TaskStatusChange:
    """Move a task to *to_status* and append the change to its history.

    Completion timestamps are handled by :meth:`Task.save`, so marking a task
    completed here also stamps ``completed_at`` and reopening clears it.
    """

    if to_status not in VALID_STATUSES:
        raise ValueError(f"Unknown task status: {to_status!r}")

    previous = task.status
    task.status = to_status
    if to_status == "completed":
        task.completed_at = timezone.now()
    elif previous == "completed":
        task.completed_at = None
    task.save(update_fields=["status", "completed_at", "updated_at"])

    return TaskStatusChange.objects.create(
        task=task,
        from_status=previous,
        to_status=to_status,
        note=note,
    )
