"""Domain models for the Academic Hub personal management app.

The product surface is deliberately small: academics, workouts, goals, ideas,
money and the settings needed to make those areas comfortable to use. Every row
belongs to one user, so the same deployment can safely host more than one
person while remaining a private personal workspace.
"""

from __future__ import annotations

from datetime import time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, URLValidator
from django.db import models
from django.utils import timezone


# ---------------------------------------------------------------------------
# Shared choices
# ---------------------------------------------------------------------------

DAY_CHOICES = (
    (0, "Monday"),
    (1, "Tuesday"),
    (2, "Wednesday"),
    (3, "Thursday"),
    (4, "Friday"),
    (5, "Saturday"),
    (6, "Sunday"),
)

DAY_LABELS = dict(DAY_CHOICES)

COURSE_COLOURS = (
    "#6366f1",
    "#14b8a6",
    "#f59e0b",
    "#f43f5e",
    "#8b5cf6",
    "#0ea5e9",
    "#10b981",
    "#fb923c",
    "#eab308",
    "#ec4899",
)

CLASS_KIND_CHOICES = (
    ("lecture", "Lecture"),
    ("tutorial", "Tutorial"),
    ("lab", "Practical"),
    ("seminar", "Seminar"),
    ("other", "Other"),
)

STUDY_STATUS_CHOICES = (
    ("planned", "Planned"),
    ("completed", "Completed"),
    ("missed", "Missed"),
)

WORKOUT_STATUS_CHOICES = (
    ("completed", "Completed"),
    ("missed", "Missed"),
    ("rest", "Rest day"),
)

WORKOUT_KIND_CHOICES = (
    ("running", "Running"),
    ("strength", "Strength training"),
    ("pushups", "Push-ups"),
    ("stretching", "Stretching"),
    ("cycling", "Cycling"),
    ("walking", "Walking"),
    ("other", "Other"),
)

CATEGORY_CHOICES = (
    ("academic", "Academic"),
    ("fitness", "Fitness"),
    ("finance", "Finance"),
    ("personal", "Personal"),
    ("career", "Career"),
    ("other", "Other"),
)

GOAL_STATUS_CHOICES = (
    ("active", "Active"),
    ("completed", "Completed"),
)

IDEA_STATUS_CHOICES = (
    ("new", "New"),
    ("exploring", "Exploring"),
    ("converted", "Converted"),
    ("archived", "Archived"),
)

TRANSACTION_KIND_CHOICES = (
    ("income", "Income"),
    ("expense", "Expense"),
)

TRANSACTION_CATEGORY_CHOICES = (
    ("allowance", "Allowance"),
    ("salary", "Salary"),
    ("gift", "Gift"),
    ("food", "Food"),
    ("transport", "Transport"),
    ("rent", "Rent"),
    ("academic", "Academic needs"),
    ("data", "Internet and data"),
    ("health", "Health"),
    ("entertainment", "Entertainment"),
    ("savings", "Savings"),
    ("other", "Other"),
)

TASK_STATUS_CHOICES = (
    ("open", "Open"),
    ("done", "Done"),
)

THEME_CHOICES = (
    ("system", "System"),
    ("light", "Light"),
    ("dark", "Dark"),
)

ACCENT_CHOICES = (
    ("indigo", "Indigo"),
    ("teal", "Teal"),
    ("emerald", "Emerald"),
    ("amber", "Amber"),
    ("rose", "Rose"),
    ("violet", "Violet"),
)

NOTIFICATION_CATEGORY_CHOICES = (
    ("study", "Study sessions"),
    ("lecture", "Lectures and tutorials"),
    ("task", "Outstanding tasks"),
    ("workout", "Workout reminders"),
    ("test", "Test notification"),
)


# ---------------------------------------------------------------------------
# Academics
# ---------------------------------------------------------------------------


class Course(models.Model):
    """A subject the student is taking this semester."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hub_courses",
    )
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=120, blank=True)
    lecturer = models.CharField(max_length=120, blank=True)
    colour = models.CharField(max_length=7, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "code"], name="hub_unique_course_code_per_user"
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} – {self.name}" if self.name else self.code

    def clean(self) -> None:
        self.code = (self.code or "").strip().upper()
        self.name = (self.name or "").strip()
        if not self.code:
            raise ValidationError({"code": "Enter a course code, for example EE321."})

    def save(self, *args, **kwargs):
        self.code = (self.code or "").strip().upper()
        self.name = (self.name or "").strip()
        self.lecturer = (self.lecturer or "").strip()
        if not self.colour:
            used = set(
                Course.objects.filter(user=self.user)
                .exclude(pk=self.pk)
                .values_list("colour", flat=True)
            )
            self.colour = next(
                (colour for colour in COURSE_COLOURS if colour not in used),
                COURSE_COLOURS[Course.objects.filter(user=self.user).count() % len(COURSE_COLOURS)],
            )
        return super().save(*args, **kwargs)


class TimetableEntry(models.Model):
    """One recurring weekly class on the official university timetable."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hub_timetable_entries",
    )
    course = models.ForeignKey(
        Course, on_delete=models.CASCADE, related_name="timetable_entries"
    )
    day = models.PositiveSmallIntegerField(choices=DAY_CHOICES)
    start_time = models.TimeField()
    end_time = models.TimeField()
    venue = models.CharField(max_length=120, blank=True)
    kind = models.CharField(
        max_length=20, choices=CLASS_KIND_CHOICES, default="lecture"
    )
    notes = models.CharField(max_length=240, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["day", "start_time"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(day__gte=0, day__lte=6),
                name="hub_timetable_day_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="hub_timetable_end_after_start",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.course.code} · {self.get_day_display()} {self.start_time:%H:%M}"

    def clean(self) -> None:
        errors: dict[str, str] = {}
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            errors["end_time"] = "The end time must be after the start time."
        if self.course_id and self.user_id and self.course.user_id != self.user_id:
            errors["course"] = "Choose one of your own courses."
        if errors:
            raise ValidationError(errors)

    @property
    def duration_minutes(self) -> int:
        start = self.start_time.hour * 60 + self.start_time.minute
        end = self.end_time.hour * 60 + self.end_time.minute
        return max(end - start, 0)


class StudySession(models.Model):
    """Time set aside for personal study, separate from the timetable."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hub_study_sessions",
    )
    courses = models.ManyToManyField(Course, related_name="study_sessions", blank=True)
    topics = models.CharField(
        max_length=200,
        help_text="What you intend to study, for example 'Problem set 3'.",
    )
    notes = models.TextField(blank=True)
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    status = models.CharField(
        max_length=20, choices=STUDY_STATUS_CHOICES, default="planned"
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "start_time"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="hub_study_end_after_start",
            )
        ]
        indexes = [models.Index(fields=["user", "date", "status"])]

    def __str__(self) -> str:
        return f"{self.topics} · {self.date:%d %b %Y}"

    def clean(self) -> None:
        errors: dict[str, str] = {}
        self.topics = (self.topics or "").strip()
        if not self.topics:
            errors["topics"] = "Enter the topics you plan to study."
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            errors["end_time"] = "The end time must be after the start time."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.topics = (self.topics or "").strip()
        if self.status == "completed" and self.completed_at is None:
            self.completed_at = timezone.now()
        if self.status != "completed":
            self.completed_at = None
        return super().save(*args, **kwargs)

    @property
    def duration_minutes(self) -> int:
        start = self.start_time.hour * 60 + self.start_time.minute
        end = self.end_time.hour * 60 + self.end_time.minute
        return max(end - start, 0)


class StudyMaterial(models.Model):
    """One semester card that opens a Google Drive folder."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hub_study_materials",
    )
    semester = models.CharField(max_length=120)
    drive_url = models.URLField(
        max_length=500,
        validators=[URLValidator(schemes=["https", "http"])],
        help_text="A Google Drive folder link.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["semester"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "semester"], name="hub_unique_material_semester"
            )
        ]

    def __str__(self) -> str:
        return self.semester

    def clean(self) -> None:
        self.semester = " ".join((self.semester or "").split())
        self.drive_url = (self.drive_url or "").strip()
        errors: dict[str, str] = {}
        if not self.semester:
            errors["semester"] = "Enter a semester or collection name."
        host = ""
        if self.drive_url:
            host = self.drive_url.split("//", 1)[-1].split("/", 1)[0].lower()
        if host and not (
            host == "drive.google.com"
            or host.endswith(".drive.google.com")
            or host == "docs.google.com"
        ):
            errors["drive_url"] = "Paste a Google Drive folder link."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.semester = " ".join((self.semester or "").split())
        self.drive_url = (self.drive_url or "").strip()
        return super().save(*args, **kwargs)


# ---------------------------------------------------------------------------
# Workout track
# ---------------------------------------------------------------------------


class WorkoutDay(models.Model):
    """The status of one calendar day, with any activities logged beneath it."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hub_workout_days",
    )
    date = models.DateField()
    status = models.CharField(
        max_length=20, choices=WORKOUT_STATUS_CHOICES, default="completed"
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "date"], name="hub_unique_workout_day"
            )
        ]
        indexes = [models.Index(fields=["user", "date"])]

    def __str__(self) -> str:
        return f"{self.date:%d %b %Y} · {self.get_status_display()}"

    @property
    def total_minutes(self) -> int:
        return sum(activity.duration_minutes for activity in self.activities.all())


class WorkoutActivity(models.Model):
    """One activity recorded on a workout day."""

    day = models.ForeignKey(
        WorkoutDay, on_delete=models.CASCADE, related_name="activities"
    )
    kind = models.CharField(max_length=20, choices=WORKOUT_KIND_CHOICES)
    duration_minutes = models.PositiveSmallIntegerField(
        default=30, validators=[MinValueValidator(1), MaxValueValidator(1440)]
    )
    notes = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} · {self.duration_minutes} min"


# ---------------------------------------------------------------------------
# Goals and ideas
# ---------------------------------------------------------------------------


class Goal(models.Model):
    """A personal goal with a preserved creation date and completion timestamp."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hub_goals",
    )
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    category = models.CharField(
        max_length=20, choices=CATEGORY_CHOICES, default="personal"
    )
    start_date = models.DateField()
    target_date = models.DateField()
    desired_outcome = models.TextField(blank=True)
    status = models.CharField(
        max_length=20, choices=GOAL_STATUS_CHOICES, default="active"
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["status", "target_date", "-created_at"]
        indexes = [models.Index(fields=["user", "status", "target_date"])]

    def __str__(self) -> str:
        return self.title

    def clean(self) -> None:
        self.title = " ".join((self.title or "").split())
        errors: dict[str, str] = {}
        if not self.title:
            errors["title"] = "Enter a goal title."
        if self.start_date and self.target_date and self.target_date < self.start_date:
            errors["target_date"] = "The target date cannot be before the start date."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.title = " ".join((self.title or "").split())
        if self.status == "completed" and self.completed_at is None:
            self.completed_at = timezone.now()
        return super().save(*args, **kwargs)


class GoalStatusEvent(models.Model):
    """Immutable audit trail for completion and reopening of a goal."""

    goal = models.ForeignKey(
        Goal, on_delete=models.CASCADE, related_name="status_events"
    )
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["occurred_at", "pk"]

    def __str__(self) -> str:
        return f"Goal {self.goal_id}: {self.from_status or 'created'} → {self.to_status}"


class Idea(models.Model):
    """A lightweight captured idea that can become a goal."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hub_ideas",
    )
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    category = models.CharField(
        max_length=20, choices=CATEGORY_CHOICES, default="personal"
    )
    status = models.CharField(
        max_length=20, choices=IDEA_STATUS_CHOICES, default="new"
    )
    converted_goal = models.ForeignKey(
        Goal,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="source_ideas",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "status", "-created_at"])]

    def __str__(self) -> str:
        return self.title

    def clean(self) -> None:
        self.title = " ".join((self.title or "").split())
        if not self.title:
            raise ValidationError({"title": "Enter an idea title."})

    def save(self, *args, **kwargs):
        self.title = " ".join((self.title or "").split())
        return super().save(*args, **kwargs)


# ---------------------------------------------------------------------------
# Money track
# ---------------------------------------------------------------------------


class FinanceProfile(models.Model):
    """Opening balance for the user's personal money tracker."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="finance_profile",
    )
    opening_balance = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("0.00")
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Finance profile for {self.user}"


class Transaction(models.Model):
    """One income or expense entry."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hub_transactions",
    )
    kind = models.CharField(max_length=20, choices=TRANSACTION_KIND_CHOICES)
    description = models.CharField(max_length=180)
    category = models.CharField(
        max_length=30, choices=TRANSACTION_CATEGORY_CHOICES, default="other"
    )
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        indexes = [
            models.Index(fields=["user", "date"]),
            models.Index(fields=["user", "kind", "category"]),
        ]

    def __str__(self) -> str:
        return f"{self.description} · {self.amount}"

    def clean(self) -> None:
        self.description = " ".join((self.description or "").split())
        errors: dict[str, str] = {}
        if not self.description:
            errors["description"] = "Enter a short description."
        if self.amount is not None and self.amount <= 0:
            errors["amount"] = "Enter an amount greater than zero."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.description = " ".join((self.description or "").split())
        return super().save(*args, **kwargs)


# ---------------------------------------------------------------------------
# Tasks (shown on Overview)
# ---------------------------------------------------------------------------


class Task(models.Model):
    """A lightweight outstanding task shown on the dashboard."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hub_tasks",
    )
    title = models.CharField(max_length=200)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=TASK_STATUS_CHOICES, default="open")
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["status", "due_date", "-created_at"]
        indexes = [models.Index(fields=["user", "status", "due_date"])]

    def __str__(self) -> str:
        return self.title

    def clean(self) -> None:
        self.title = " ".join((self.title or "").split())
        if not self.title:
            raise ValidationError({"title": "Enter a task title."})

    def save(self, *args, **kwargs):
        self.title = " ".join((self.title or "").split())
        if self.status == "done" and self.completed_at is None:
            self.completed_at = timezone.now()
        if self.status != "done":
            self.completed_at = None
        return super().save(*args, **kwargs)


# ---------------------------------------------------------------------------
# Preferences and notifications
# ---------------------------------------------------------------------------


class UserSettings(models.Model):
    """Persisted appearance and notification preferences."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hub_settings",
    )
    theme = models.CharField(max_length=10, choices=THEME_CHOICES, default="system")
    accent = models.CharField(max_length=20, choices=ACCENT_CHOICES, default="indigo")

    notifications_enabled = models.BooleanField(default=True)
    study_notifications = models.BooleanField(default=True)
    lecture_notifications = models.BooleanField(default=True)
    task_notifications = models.BooleanField(default=True)
    workout_notifications = models.BooleanField(default=True)
    workout_reminder_time = models.TimeField(default=time(18, 0))

    install_prompt_dismissed = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "user settings"
        verbose_name_plural = "user settings"

    def __str__(self) -> str:
        return f"Settings for {self.user}"

    @classmethod
    def for_user(cls, user) -> "UserSettings":
        obj, _ = cls.objects.get_or_create(user=user)
        return obj


class PushSubscription(models.Model):
    """One browser or Android device subscribed to Web Push."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hub_push_subscriptions",
    )
    endpoint = models.URLField(max_length=600, unique=True)
    p256dh = models.CharField(max_length=255)
    auth = models.CharField(max_length=255)
    user_agent = models.CharField(max_length=300, blank=True)
    is_active = models.BooleanField(default=True)
    last_seen_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-last_seen_at"]
        indexes = [models.Index(fields=["user", "is_active"])]

    def __str__(self) -> str:
        return self.endpoint[:60]

    @property
    def short_label(self) -> str:
        host = (self.endpoint or "").split("//", 1)[-1].split("/", 1)[0]
        return host or "Push device"

    def as_subscription_info(self) -> dict:
        return {
            "endpoint": self.endpoint,
            "keys": {"p256dh": self.p256dh, "auth": self.auth},
        }


class NotificationLog(models.Model):
    """Delivery record used to prevent duplicate reminders and aid debugging."""

    STATUS_CHOICES = (
        ("sent", "Sent"),
        ("failed", "Failed"),
        ("no_device", "No device"),
        ("skipped", "Skipped"),
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hub_notification_logs",
    )
    dedupe_key = models.CharField(max_length=255, unique=True)
    category = models.CharField(
        max_length=20, choices=NOTIFICATION_CATEGORY_CHOICES
    )
    title = models.CharField(max_length=180)
    body = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.dedupe_key} ({self.status})"


# ---------------------------------------------------------------------------
# Small display helpers used by the API layer
# ---------------------------------------------------------------------------


def date_window(days: int, today=None) -> tuple:
    today = today or timezone.localdate()
    return today - timedelta(days=days - 1), today
