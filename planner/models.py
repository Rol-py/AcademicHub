"""Study planner models: one-off and recurring study blocks plus history.

A study block is deliberately separate from :class:`academics.models.TimetableSession`.
Lectures describe when teaching happens; study blocks describe time the student
has set aside. Keeping them apart means a study block can be completed, missed,
cancelled or rescheduled without altering the timetable.
"""

from __future__ import annotations

from datetime import time

from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone

#: The status lifecycle of a study block. ``rescheduled`` is only set by the
#: approved rescheduling flow; it is never chosen directly.
STATUS_CHOICES = (
    ("planned", "Planned"),
    ("completed", "Completed"),
    ("missed", "Missed"),
    ("cancelled", "Cancelled"),
    ("rescheduled", "Rescheduled"),
)

#: Statuses that still occupy time and can therefore clash with something else.
OCCUPYING_STATUSES = ("planned", "completed")

#: Statuses that count towards the workload the student committed to.
COMMITTED_STATUSES = ("planned", "completed", "missed")

#: Study blocks may sit outside the 07:00–20:00 teaching window.
STUDY_WINDOW_START = time(6, 0)
STUDY_WINDOW_END = time(22, 0)

#: Recurring weekly plans may fall on any day of the week.
STUDY_DAY_CHOICES = (
    (0, "Monday"),
    (1, "Tuesday"),
    (2, "Wednesday"),
    (3, "Thursday"),
    (4, "Friday"),
    (5, "Saturday"),
    (6, "Sunday"),
)


class StudySession(models.Model):
    """One block of time set aside for focused study."""

    course = models.ForeignKey(
        "academics.Course",
        on_delete=models.PROTECT,
        related_name="study_sessions",
    )
    title = models.CharField(
        max_length=160,
        help_text="What this block is for, for example 'Problem set 3'.",
    )
    objective = models.TextField(
        blank=True,
        help_text=(
            "What you intend to do. A completed block records time spent — it "
            "does not mean the subject is mastered."
        ),
    )
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="planned",
    )
    recurrence_group = models.UUIDField(
        null=True,
        blank=True,
        editable=False,
        db_index=True,
        help_text="Shared identifier for occurrences created as one weekly plan.",
    )
    rescheduled_from = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rescheduled_sessions",
        help_text="The missed block this one replaces, when created by rescheduling.",
    )
    reschedule_note = models.CharField(
        max_length=240,
        blank=True,
        help_text="Why the approved replacement slot was chosen.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "start_time"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="planner_end_after_start",
            ),
            models.UniqueConstraint(
                fields=["recurrence_group", "date"],
                condition=models.Q(recurrence_group__isnull=False),
                name="planner_one_occurrence_per_day",
            ),
        ]
        indexes = [
            models.Index(fields=["date", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.course.code} · {self.title} · {self.date:%d %b %Y}"

    def clean(self) -> None:
        self.title = (self.title or "").strip()
        errors: dict[str, str] = {}

        if not self.title:
            errors["title"] = "Enter a short focus for this study block."

        if self.start_time and self.end_time:
            if self.end_time <= self.start_time:
                errors["end_time"] = "The end time must be after the start time."
            elif (
                self.start_time < STUDY_WINDOW_START
                or self.end_time > STUDY_WINDOW_END
            ):
                errors["start_time"] = (
                    "Study blocks must fit between 06:00 and 22:00."
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.title = (self.title or "").strip()
        return super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("planner:session_detail", args=[self.pk])

    # ------------------------------------------------------------------
    # Display helpers
    # ------------------------------------------------------------------

    @property
    def duration_minutes(self) -> int:
        start = self.start_time.hour * 60 + self.start_time.minute
        end = self.end_time.hour * 60 + self.end_time.minute
        return max(end - start, 0)

    @property
    def duration_hours(self) -> float:
        return self.duration_minutes / 60

    @property
    def time_label(self) -> str:
        return f"{self.start_time:%H:%M}–{self.end_time:%H:%M}"

    @property
    def day_label(self) -> str:
        return f"{self.date:%A}"

    @property
    def date_label(self) -> str:
        return f"{self.date:%a %d %b %Y}"

    @property
    def status_label(self) -> str:
        return self.get_status_display()

    @property
    def is_today(self) -> bool:
        return self.date == timezone.localdate()

    @property
    def is_past(self) -> bool:
        return self.date < timezone.localdate()

    @property
    def is_recurring(self) -> bool:
        return self.recurrence_group is not None

    @property
    def can_edit(self) -> bool:
        return self.status == "planned"

    @property
    def can_reschedule(self) -> bool:
        return self.status == "missed" and not self.rescheduled_sessions.exists()

    @property
    def can_reopen(self) -> bool:
        if self.status not in {"completed", "missed", "cancelled"}:
            return False
        return not self.rescheduled_sessions.exists()

    # ------------------------------------------------------------------
    # Conflict detection (delegated so the query logic lives in one module)
    # ------------------------------------------------------------------

    def conflict_items(self) -> list[dict]:
        """Return a list of human-readable conflicts for this block."""

        from .conflicts import session_conflicts

        return session_conflicts(self)
