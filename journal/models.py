"""Phase 4 models: class-representative notes, quick captures and outcomes.

Three records live here, each with a deliberately different shape:

* :class:`CRNote` — a durable class-representative record with a follow-up date.
* :class:`Capture` — a fast inbox item that is sorted later.
* :class:`Activity` — one scheduled event and, separately, its reflection.

Activities never erase their past. Status changes are written to
:class:`ActivityStatusChange`, and rescheduling creates a linked replacement
instead of overwriting the original.
"""

from __future__ import annotations

from datetime import timedelta

from django.db import models
from django.urls import reverse
from django.utils import timezone

# ---------------------------------------------------------------------------
# CR Notebook
# ---------------------------------------------------------------------------

CR_CATEGORY_CHOICES = (
    ("lecturer_instruction", "Lecturer instruction"),
    ("announcement", "Class announcement"),
    ("schedule_change", "Schedule change"),
    ("academic_info", "Academic information"),
    ("meeting_note", "Class meeting note"),
    ("follow_up", "Follow-up responsibility"),
    ("pending_issue", "Pending issue"),
    ("deadline", "Deadline"),
    ("other", "Other"),
)

CR_PRIORITY_CHOICES = (
    ("low", "Low"),
    ("normal", "Normal"),
    ("high", "High"),
    ("urgent", "Urgent"),
)

CR_STATUS_CHOICES = (
    ("open", "Open"),
    ("in_progress", "In progress"),
    ("waiting", "Waiting"),
    ("resolved", "Resolved"),
    ("archived", "Archived"),
)

CR_ACTIVE_STATUSES = ("open", "in_progress", "waiting")
CR_CLOSED_STATUSES = ("resolved", "archived")


class CRNote(models.Model):
    """One class-representative duty, instruction or announcement."""

    title = models.CharField(max_length=180)
    category = models.CharField(
        max_length=30,
        choices=CR_CATEGORY_CHOICES,
        default="academic_info",
    )
    description = models.TextField(
        blank=True,
        help_text="What was said or agreed, and anything the class needs to know.",
    )
    date = models.DateField(default=timezone.localdate)
    course = models.ForeignKey(
        "academics.Course",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cr_notes",
    )
    lecturer = models.ForeignKey(
        "academics.Lecturer",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cr_notes",
    )
    priority = models.CharField(
        max_length=10,
        choices=CR_PRIORITY_CHOICES,
        default="normal",
    )
    status = models.CharField(
        max_length=20,
        choices=CR_STATUS_CHOICES,
        default="open",
    )
    follow_up_date = models.DateField(
        null=True,
        blank=True,
        help_text="Optional date when this needs a follow-up or must be closed.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        indexes = [
            models.Index(fields=["status", "follow_up_date"]),
            models.Index(fields=["-date"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} · {self.date:%d %b %Y}"

    def clean(self) -> None:
        from django.core.exceptions import ValidationError

        self.title = (self.title or "").strip()
        errors: dict[str, str] = {}
        if not self.title:
            errors["title"] = "Enter a short title for this record."
        if self.follow_up_date and self.date and self.follow_up_date < self.date:
            errors["follow_up_date"] = (
                "The follow-up date cannot be before the date of the record."
            )
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.title = (self.title or "").strip()
        return super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("journal:notebook_detail", args=[self.pk])

    # ------------------------------------------------------------------
    # Display helpers
    # ------------------------------------------------------------------

    @property
    def category_label(self) -> str:
        return self.get_category_display()

    @property
    def priority_label(self) -> str:
        return self.get_priority_display()

    @property
    def status_label(self) -> str:
        return self.get_status_display()

    @property
    def is_active(self) -> bool:
        return self.status in CR_ACTIVE_STATUSES

    @property
    def is_overdue(self) -> bool:
        return bool(
            self.is_active
            and self.follow_up_date
            and self.follow_up_date < timezone.localdate()
        )

    @property
    def is_due_today(self) -> bool:
        return bool(
            self.is_active
            and self.follow_up_date
            and self.follow_up_date == timezone.localdate()
        )

    @property
    def is_due_soon(self) -> bool:
        if not self.is_active or not self.follow_up_date:
            return False
        today = timezone.localdate()
        return today <= self.follow_up_date <= today + timedelta(days=7)

    @property
    def follow_up_state(self) -> str:
        if not self.follow_up_date or not self.is_active:
            return ""
        if self.is_overdue:
            return "overdue"
        if self.is_due_today:
            return "today"
        if self.is_due_soon:
            return "soon"
        return "scheduled"

    @property
    def follow_up_label(self) -> str:
        if not self.follow_up_date:
            return "No follow-up date"
        return f"Follow up {self.follow_up_date:%a %d %b %Y}"


# ---------------------------------------------------------------------------
# Quick Capture
# ---------------------------------------------------------------------------

CAPTURE_CATEGORY_CHOICES = (
    ("idea", "Idea"),
    ("reminder", "Reminder"),
    ("academic", "Academic information"),
    ("project", "Project concept"),
    ("personal", "Personal thought"),
    ("task", "Task to organise"),
    ("other", "Other"),
)

CAPTURE_STATUS_CHOICES = (
    ("inbox", "Inbox"),
    ("organised", "Organised"),
    ("archived", "Archived"),
)


class Capture(models.Model):
    """A fast, low-friction note that can be sorted later."""

    content = models.TextField(
        help_text="Write it down now. You can organise it later.",
    )
    category = models.CharField(
        max_length=20,
        choices=CAPTURE_CATEGORY_CHOICES,
        default="idea",
    )
    status = models.CharField(
        max_length=20,
        choices=CAPTURE_STATUS_CHOICES,
        default="inbox",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    organised_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "-created_at"]),
        ]

    def __str__(self) -> str:
        content = (self.content or "").strip()
        first_line = content.splitlines()[0] if content else ""
        return first_line[:80] or "Untitled capture"

    def clean(self) -> None:
        from django.core.exceptions import ValidationError

        self.content = (self.content or "").strip()
        if not self.content:
            raise ValidationError({"content": "Write something before saving."})

    def save(self, *args, **kwargs):
        self.content = (self.content or "").strip()
        return super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("journal:capture_list")

    @property
    def category_label(self) -> str:
        return self.get_category_display()

    @property
    def status_label(self) -> str:
        return self.get_status_display()

    @property
    def is_inbox(self) -> bool:
        return self.status == "inbox"

    @property
    def is_archived(self) -> bool:
        return self.status == "archived"


# ---------------------------------------------------------------------------
# Event completion and experience journal
# ---------------------------------------------------------------------------

ACTIVITY_TYPE_CHOICES = (
    ("lecture", "Lecture"),
    ("study_session", "Study session"),
    ("group_discussion", "Group discussion"),
    ("practical", "Practical session"),
    ("university_event", "University event"),
    ("meeting", "Meeting"),
    ("personal_task", "Personal task"),
    ("assignment", "Assignment"),
    ("other", "Other"),
)

ACTIVITY_STATUS_CHOICES = (
    ("planned", "Planned"),
    ("in_progress", "In progress"),
    ("completed", "Completed"),
    ("missed", "Missed"),
    ("rescheduled", "Rescheduled"),
    ("cancelled", "Cancelled"),
)

ACTIVITY_OPEN_STATUSES = ("planned", "in_progress")
ACTIVITY_CLOSED_STATUSES = ("completed", "missed", "rescheduled", "cancelled")

#: The five optional reflection prompts, in the order they are shown.
REFLECTION_QUESTIONS = (
    ("accomplished", "What did you accomplish?"),
    ("learning", "What knowledge or experience did you gain?"),
    ("challenges", "What challenges did you encounter?"),
    ("improvements", "What should you improve next time?"),
    ("additional_notes", "Additional notes"),
)

REFLECTION_FIELDS = tuple(field for field, _ in REFLECTION_QUESTIONS)


class Activity(models.Model):
    """One scheduled event plus its optional, separately saved reflection."""

    title = models.CharField(max_length=180)
    activity_type = models.CharField(
        max_length=30,
        choices=ACTIVITY_TYPE_CHOICES,
        default="other",
    )
    course = models.ForeignKey(
        "academics.Course",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="journal_activities",
    )
    date = models.DateField(default=timezone.localdate)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    location = models.CharField(max_length=120, blank=True)
    status = models.CharField(
        max_length=20,
        choices=ACTIVITY_STATUS_CHOICES,
        default="planned",
    )
    completed_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Set when the activity is marked completed, even without a reflection.",
    )

    # Reflection is deliberately separate from completion.
    accomplished = models.TextField(
        blank=True,
        help_text="What did you accomplish?",
    )
    learning = models.TextField(
        blank=True,
        help_text="What knowledge or experience did you gain?",
    )
    challenges = models.TextField(
        blank=True,
        help_text="What challenges did you encounter?",
    )
    improvements = models.TextField(
        blank=True,
        help_text="What should you improve next time?",
    )
    additional_notes = models.TextField(blank=True)
    reflection_updated_at = models.DateTimeField(null=True, blank=True)

    # Optional links back to the records that suggested this activity.
    timetable_session = models.ForeignKey(
        "academics.TimetableSession",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="journal_activities",
    )
    academic_event = models.ForeignKey(
        "academics.AcademicEvent",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="journal_activities",
    )
    study_session = models.ForeignKey(
        "planner.StudySession",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="journal_activities",
    )

    # Rescheduling keeps the original row and points to the new date/record.
    rescheduled_from = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rescheduled_activities",
    )
    rescheduled_to = models.DateField(
        null=True,
        blank=True,
        help_text="The new date chosen when this activity was rescheduled.",
    )
    reschedule_note = models.CharField(
        max_length=240,
        blank=True,
        help_text="Why the new date was chosen.",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "start_time", "title"]
        indexes = [
            models.Index(fields=["date", "status"]),
            models.Index(fields=["-reflection_updated_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} · {self.date:%d %b %Y}"

    def clean(self) -> None:
        from django.core.exceptions import ValidationError

        self.title = (self.title or "").strip()
        errors: dict[str, str] = {}
        if not self.title:
            errors["title"] = "Enter a title for this activity."
        if self.end_time and not self.start_time:
            errors["start_time"] = "Add a start time before an end time."
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            errors["end_time"] = "The end time must be after the start time."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.title = (self.title or "").strip()
        return super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("journal:activity_detail", args=[self.pk])

    # ------------------------------------------------------------------
    # Display helpers
    # ------------------------------------------------------------------

    @property
    def type_label(self) -> str:
        return self.get_activity_type_display()

    @property
    def status_label(self) -> str:
        return self.get_status_display()

    @property
    def time_label(self) -> str:
        if self.start_time and self.end_time:
            return f"{self.start_time:%H:%M}–{self.end_time:%H:%M}"
        if self.start_time:
            return f"{self.start_time:%H:%M}"
        return "All day"

    @property
    def date_label(self) -> str:
        return f"{self.date:%A, %d %B %Y}"

    @property
    def is_today(self) -> bool:
        return self.date == timezone.localdate()

    @property
    def is_open(self) -> bool:
        return self.status in ACTIVITY_OPEN_STATUSES

    @property
    def is_closed(self) -> bool:
        return self.status in ACTIVITY_CLOSED_STATUSES

    @property
    def is_historical(self) -> bool:
        """Records that must be preserved rather than quietly removed."""

        return self.status in {"missed", "rescheduled"}

    @property
    def has_reflection(self) -> bool:
        return any((getattr(self, field) or "").strip() for field in REFLECTION_FIELDS)

    @property
    def reflection_count(self) -> int:
        return sum(
            1 for field in REFLECTION_FIELDS if (getattr(self, field) or "").strip()
        )

    @property
    def reflection_entries(self) -> list[dict]:
        entries = []
        for field, question in REFLECTION_QUESTIONS:
            answer = (getattr(self, field) or "").strip()
            if answer:
                entries.append({"field": field, "question": question, "answer": answer})
        return entries

    @property
    def can_start(self) -> bool:
        return self.status == "planned"

    @property
    def can_complete(self) -> bool:
        return self.status in ACTIVITY_OPEN_STATUSES

    @property
    def can_mark_missed(self) -> bool:
        return self.status in ACTIVITY_OPEN_STATUSES

    @property
    def can_cancel(self) -> bool:
        return self.status in ACTIVITY_OPEN_STATUSES

    @property
    def can_reopen(self) -> bool:
        return self.status in {"completed", "missed", "cancelled"}

    @property
    def can_reschedule(self) -> bool:
        return self.status in {"planned", "missed"} and not self.rescheduled_activities.exists()


class ActivityStatusChange(models.Model):
    """An append-only audit trail for every activity status change."""

    activity = models.ForeignKey(
        Activity,
        on_delete=models.CASCADE,
        related_name="status_changes",
    )
    from_status = models.CharField(
        max_length=20,
        choices=ACTIVITY_STATUS_CHOICES,
        blank=True,
    )
    to_status = models.CharField(
        max_length=20,
        choices=ACTIVITY_STATUS_CHOICES,
    )
    note = models.CharField(max_length=240, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["changed_at", "pk"]
        indexes = [
            models.Index(fields=["activity", "changed_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.activity_id}: {self.from_label} → {self.to_label}"

    @property
    def from_label(self) -> str:
        if not self.from_status:
            return "Created"
        return dict(ACTIVITY_STATUS_CHOICES).get(self.from_status, self.from_status)

    @property
    def to_label(self) -> str:
        return dict(ACTIVITY_STATUS_CHOICES).get(self.to_status, self.to_status)
