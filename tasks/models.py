"""Tasks and projects.

The workspace already records *scheduled* work in three other places:

* :class:`academics.models.AcademicEvent` — dated academic commitments (CATs,
  tests, exams, assignment deadlines).
* :class:`planner.models.StudySession` — time set aside to study.
* :class:`journal.models.Activity` — an event plus its reflection, including
  ``personal_task`` rows.

Those records are about *when* something happens. A :class:`Task` is about *what*
has to be done and whether it is finished: a piece of coursework, a submission, a
reading, a group-project deliverable. Keeping it separate means a task can be
created, prioritised, broken into subtasks and completed without pretending it is
a lecture or a study block, and without duplicating any of them.

:class:`Project` groups tasks that belong to one larger piece of work. Progress is
derived from the tasks themselves — it is never stored, so it can never drift.
"""

from __future__ import annotations

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone

# ---------------------------------------------------------------------------
# Choices
# ---------------------------------------------------------------------------

PRIORITY_CHOICES = (
    ("low", "Low"),
    ("medium", "Medium"),
    ("high", "High"),
    ("urgent", "Urgent"),
)

#: Highest priority first — used for ordering and for the "needs attention" list.
PRIORITY_RANK = {"urgent": 0, "high": 1, "medium": 2, "low": 3}

TASK_STATUS_CHOICES = (
    ("not_started", "Not started"),
    ("in_progress", "In progress"),
    ("completed", "Completed"),
    ("cancelled", "Cancelled"),
)

#: Statuses that still need work. Everything else is closed.
TASK_OPEN_STATUSES = ("not_started", "in_progress")
TASK_CLOSED_STATUSES = ("completed", "cancelled")

PROJECT_STATUS_CHOICES = (
    ("planning", "Planning"),
    ("active", "Active"),
    ("on_hold", "On hold"),
    ("completed", "Completed"),
)

PROJECT_OPEN_STATUSES = ("planning", "active", "on_hold")

#: The window within which an open task counts as "due soon".
UPCOMING_DAYS = 7


# ---------------------------------------------------------------------------
# Project
# ---------------------------------------------------------------------------


class Project(models.Model):
    """A body of work that several tasks belong to."""

    name = models.CharField(max_length=180)
    description = models.TextField(
        blank=True,
        help_text="What the project is for, and what finished looks like.",
    )
    start_date = models.DateField(
        null=True,
        blank=True,
        help_text="Optional. When work on the project begins.",
    )
    target_date = models.DateField(
        null=True,
        blank=True,
        help_text="Optional. The date you are aiming to finish by.",
    )
    status = models.CharField(
        max_length=20,
        choices=PROJECT_STATUS_CHOICES,
        default="planning",
    )
    priority = models.CharField(
        max_length=10,
        choices=PRIORITY_CHOICES,
        default="medium",
    )
    is_archived = models.BooleanField(
        default=False,
        help_text="Archived projects are hidden from the active list but kept intact.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["is_archived", "name"]
        indexes = [
            models.Index(fields=["is_archived", "status"]),
            models.Index(fields=["-updated_at"]),
        ]

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        self.name = " ".join((self.name or "").split())
        errors: dict[str, str] = {}
        if not self.name:
            errors["name"] = "Enter a project name."
        if (
            self.start_date
            and self.target_date
            and self.target_date < self.start_date
        ):
            errors["target_date"] = (
                "The target date cannot be before the project start date."
            )
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.name = " ".join((self.name or "").split())
        return super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("tasks:project_detail", args=[self.pk])

    # ------------------------------------------------------------------
    # Display helpers
    # ------------------------------------------------------------------

    @property
    def status_label(self) -> str:
        return self.get_status_display()

    @property
    def priority_label(self) -> str:
        return self.get_priority_display()

    @property
    def priority_css(self) -> str:
        """Map the priority onto the workspace ``.priority--*`` classes."""

        return "normal" if self.priority == "medium" else self.priority

    @property
    def status_css(self) -> str:
        """Map the project status onto the workspace ``.state--*`` classes."""

        return {
            "planning": "planned",
            "active": "open",
            "on_hold": "waiting",
            "completed": "completed",
        }.get(self.status, "open")

    @property
    def is_open(self) -> bool:
        return self.status in PROJECT_OPEN_STATUSES and not self.is_archived

    @property
    def is_completed(self) -> bool:
        return self.status == "completed"

    @property
    def is_overdue(self) -> bool:
        return bool(
            self.is_open
            and self.target_date
            and self.target_date < timezone.localdate()
            and not self.is_completed
        )

    @property
    def days_remaining(self) -> int | None:
        if not self.target_date:
            return None
        return (self.target_date - timezone.localdate()).days

    @property
    def target_label(self) -> str:
        if not self.target_date:
            return "No target date"
        return f"Target {self.target_date:%a %d %b %Y}"

    # ------------------------------------------------------------------
    # Progress, derived from the tasks so it can never drift
    # ------------------------------------------------------------------

    def task_queryset(self):
        return self.tasks.all()

    @property
    def task_count(self) -> int:
        return self.tasks.count()

    @property
    def completed_task_count(self) -> int:
        return self.tasks.filter(status="completed").count()

    @property
    def outstanding_task_count(self) -> int:
        return self.tasks.filter(status__in=TASK_OPEN_STATUSES).count()

    @property
    def overdue_task_count(self) -> int:
        return self.tasks.filter(
            status__in=TASK_OPEN_STATUSES,
            deadline__lt=timezone.localdate(),
        ).count()

    @property
    def progress_percent(self) -> int:
        """Completed tasks as a percentage of all tasks in the project.

        Cancelled tasks are excluded from the denominator so a project is not
        penalised for work that was deliberately dropped.
        """

        considered = self.tasks.exclude(status="cancelled").count()
        if not considered:
            return 0
        return round(self.completed_task_count / considered * 100)

    @property
    def next_deadline(self):
        """The soonest deadline among this project's open tasks, if any."""

        return (
            self.tasks.filter(status__in=TASK_OPEN_STATUSES, deadline__isnull=False)
            .order_by("deadline")
            .first()
        )


# ---------------------------------------------------------------------------
# Task
# ---------------------------------------------------------------------------


class Task(models.Model):
    """One concrete thing to do, optionally part of a project or a larger task."""

    title = models.CharField(max_length=200)
    description = models.TextField(
        blank=True,
        help_text="Any detail that helps you finish this without re-reading the brief.",
    )
    course = models.ForeignKey(
        "academics.Course",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="tasks",
    )
    project = models.ForeignKey(
        Project,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="tasks",
    )
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="subtasks",
        help_text="Set when this task is a step inside a larger task.",
    )

    start_date = models.DateField(
        null=True,
        blank=True,
        help_text="Optional. When you intend to start.",
    )
    deadline = models.DateField(
        null=True,
        blank=True,
        help_text="Optional. When this must be done.",
    )
    deadline_time = models.TimeField(
        null=True,
        blank=True,
        help_text="Optional. Use with a deadline for a time-specific due time.",
    )

    priority = models.CharField(
        max_length=10,
        choices=PRIORITY_CHOICES,
        default="medium",
    )
    status = models.CharField(
        max_length=20,
        choices=TASK_STATUS_CHOICES,
        default="not_started",
    )
    completed_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Set automatically when the task is marked completed.",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["status", "deadline", "-priority", "title"]
        indexes = [
            models.Index(fields=["status", "deadline"]),
            models.Index(fields=["project", "status"]),
            models.Index(fields=["-created_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(parent__isnull=True)
                | ~models.Q(pk=models.F("parent_id")),
                name="task_parent_is_not_itself",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def clean(self) -> None:
        self.title = " ".join((self.title or "").split())
        errors: dict[str, str] = {}
        if not self.title:
            errors["title"] = "Enter a task title."
        if (
            self.start_date
            and self.deadline
            and self.deadline < self.start_date
        ):
            errors["deadline"] = (
                "The deadline cannot be before the start date."
            )
        if self.deadline_time and not self.deadline:
            errors["deadline_time"] = "Add a deadline date before a deadline time."
        if self.parent_id and self.pk and self.parent_id == self.pk:
            errors["parent"] = "A task cannot be its own subtask."
        if self.parent_id:
            parent = self.parent
            if parent is not None and parent.parent_id is not None:
                errors["parent"] = (
                    "Subtasks cannot be nested more than one level deep."
                )
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.title = " ".join((self.title or "").split())
        if self.status == "completed" and self.completed_at is None:
            self.completed_at = timezone.now()
        elif self.status != "completed":
            self.completed_at = None
        return super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("tasks:detail", args=[self.pk])

    # ------------------------------------------------------------------
    # Display helpers
    # ------------------------------------------------------------------

    @property
    def priority_label(self) -> str:
        return self.get_priority_display()

    @property
    def priority_css(self) -> str:
        """Map the priority onto the workspace ``.priority--*`` classes."""

        return "normal" if self.priority == "medium" else self.priority

    @property
    def status_css(self) -> str:
        """Map the task status onto the workspace ``.state--*`` classes."""

        return {
            "not_started": "open",
            "in_progress": "in_progress",
            "completed": "completed",
            "cancelled": "cancelled",
        }.get(self.status, "open")

    @property
    def status_label(self) -> str:
        return self.get_status_display()

    @property
    def is_open(self) -> bool:
        return self.status in TASK_OPEN_STATUSES

    @property
    def is_closed(self) -> bool:
        return self.status in TASK_CLOSED_STATUSES

    @property
    def is_completed(self) -> bool:
        return self.status == "completed"

    @property
    def is_subtask(self) -> bool:
        return self.parent_id is not None

    @property
    def has_subtasks(self) -> bool:
        return self.subtasks.exists()

    @property
    def subtask_count(self) -> int:
        return self.subtasks.count()

    @property
    def completed_subtask_count(self) -> int:
        return self.subtasks.filter(status="completed").count()

    @property
    def subtask_progress_percent(self) -> int:
        total = self.subtask_count
        if not total:
            return 0
        return round(self.completed_subtask_count / total * 100)

    @property
    def is_overdue(self) -> bool:
        return bool(
            self.is_open
            and self.deadline
            and self.deadline < timezone.localdate()
        )

    @property
    def is_due_today(self) -> bool:
        return bool(
            self.is_open
            and self.deadline
            and self.deadline == timezone.localdate()
        )

    @property
    def is_due_soon(self) -> bool:
        if not self.is_open or not self.deadline:
            return False
        today = timezone.localdate()
        return today <= self.deadline <= today + timedelta(days=UPCOMING_DAYS)

    @property
    def due_state(self) -> str:
        """A short machine-readable state used for styling: overdue/today/soon."""

        if not self.is_open or not self.deadline:
            return ""
        if self.is_overdue:
            return "overdue"
        if self.is_due_today:
            return "today"
        if self.is_due_soon:
            return "soon"
        return "scheduled"

    @property
    def deadline_label(self) -> str:
        if not self.deadline:
            return "No deadline"
        if self.deadline_time:
            return f"Due {self.deadline:%a %d %b %Y} at {self.deadline_time:%H:%M}"
        return f"Due {self.deadline:%a %d %b %Y}"

    @property
    def start_label(self) -> str:
        if not self.start_date:
            return "No start date"
        return f"Start {self.start_date:%a %d %b %Y}"

    @property
    def days_remaining(self) -> int | None:
        if not self.deadline:
            return None
        return (self.deadline - timezone.localdate()).days

    @property
    def can_complete(self) -> bool:
        return self.is_open

    @property
    def can_reopen(self) -> bool:
        return self.is_closed

    @property
    def priority_rank(self) -> int:
        return PRIORITY_RANK.get(self.priority, 99)


class TaskStatusChange(models.Model):
    """An append-only record of a task moving between statuses.

    The task itself keeps only its current status, but the completion date and
    the path it took are useful history, so they are never overwritten.
    """

    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name="status_changes",
    )
    from_status = models.CharField(
        max_length=20,
        choices=TASK_STATUS_CHOICES,
        blank=True,
    )
    to_status = models.CharField(
        max_length=20,
        choices=TASK_STATUS_CHOICES,
    )
    note = models.CharField(max_length=240, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["changed_at", "pk"]
        indexes = [
            models.Index(fields=["task", "changed_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.task_id}: {self.from_label} → {self.to_label}"

    @property
    def from_label(self) -> str:
        if not self.from_status:
            return "Created"
        return dict(TASK_STATUS_CHOICES).get(self.from_status, self.from_status)

    @property
    def to_label(self) -> str:
        return dict(TASK_STATUS_CHOICES).get(self.to_status, self.to_status)
