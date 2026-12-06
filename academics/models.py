"""Academic data model: courses, staff, venues, timetable and calendar events.

The timetable model is deliberately plain: one row per weekly lecture, with the
day stored as an integer (Monday = 0) so future features such as the study
planner and notifications can query it without parsing display strings.
"""

from __future__ import annotations

from datetime import time

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, RegexValidator
from django.db import models

#: Weekday choices. Only Monday–Friday are supported by the weekly timetable.
DAY_CHOICES = (
    (0, "Monday"),
    (1, "Tuesday"),
    (2, "Wednesday"),
    (3, "Thursday"),
    (4, "Friday"),
)

WEEKDAYS: dict[str, int] = {label.lower(): value for value, label in DAY_CHOICES}

#: The fixed teaching window rendered by the weekly grid.
GRID_START = time(7, 0)
GRID_END = time(20, 0)

#: Distinct, readable course accents used by the timetable.
COURSE_COLOURS = (
    "#8b9cff",
    "#3dd6c4",
    "#f0b45c",
    "#ff8090",
    "#c084fc",
    "#60a5fa",
    "#f472b6",
    "#4ade80",
    "#facc15",
    "#fb923c",
)

COURSE_CODE_VALIDATOR = RegexValidator(
    regex=r"^[A-Z][A-Z0-9_-]{1,19}$",
    message=(
        "Use 2–20 characters starting with a letter. Letters, numbers, "
        "hyphens and underscores are allowed."
    ),
)

EVENT_TYPE_CHOICES = (
    ("cat", "CAT"),
    ("test", "Test"),
    ("assignment", "Assignment"),
    ("exam", "Examination"),
    ("deadline", "Deadline"),
    ("other", "Other"),
)


class Lecturer(models.Model):
    """A member of teaching staff."""

    name = models.CharField(max_length=120)
    email = models.EmailField(blank=True)
    department = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        self.name = self.name.strip()
        if not self.name:
            raise ValidationError({"name": "Enter the lecturer's name."})
        if self.pk and Lecturer.objects.filter(name__iexact=self.name).exclude(pk=self.pk).exists():
            raise ValidationError({"name": "A lecturer with this name already exists."})


class Venue(models.Model):
    """A room, laboratory or lecture theatre."""

    name = models.CharField(max_length=120, unique=True)
    building = models.CharField(max_length=120, blank=True)
    capacity = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        self.name = " ".join(self.name.split())
        if not self.name:
            raise ValidationError({"name": "Enter a venue name."})
        if self.pk and Venue.objects.filter(name__iexact=self.name).exclude(pk=self.pk).exists():
            raise ValidationError({"name": "A venue with this name already exists."})

    @property
    def label(self) -> str:
        return f"{self.name}, {self.building}" if self.building else self.name


class Course(models.Model):
    """A course/module the student is taking this semester."""

    code = models.CharField(
        max_length=20,
        unique=True,
        validators=[COURSE_CODE_VALIDATOR],
        help_text="For example EE321.",
    )
    name = models.CharField(max_length=150)
    credits = models.PositiveSmallIntegerField(
        default=0,
        validators=[MaxValueValidator(60)],
        help_text="Credit weighting, if known. Use 0 when unknown.",
    )
    lecturer = models.ForeignKey(
        Lecturer,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="courses",
    )
    description = models.TextField(blank=True)
    colour = models.CharField(max_length=7, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"

    def clean(self) -> None:
        self.code = self.code.strip().upper()
        self.name = self.name.strip()
        if not self.name:
            raise ValidationError({"name": "Enter the course name."})
        if self.pk and Course.objects.filter(code__iexact=self.code).exclude(pk=self.pk).exists():
            raise ValidationError({"code": "A course with this code already exists."})

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        if not self.colour:
            self.colour = self._pick_colour()
        return super().save(*args, **kwargs)

    def _pick_colour(self) -> str:
        used = set(
            Course.objects.exclude(pk=self.pk)
            .exclude(colour="")
            .values_list("colour", flat=True)
        )
        for colour in COURSE_COLOURS:
            if colour not in used:
                return colour
        return COURSE_COLOURS[Course.objects.exclude(pk=self.pk).count() % len(COURSE_COLOURS)]

    @property
    def colour_tint(self) -> str:
        """Return the course colour with alpha, for block backgrounds."""
        return f"{self.colour or COURSE_COLOURS[0]}26"

    @property
    def short_name(self) -> str:
        return self.name or self.code


class TimetableSession(models.Model):
    """One weekly lecture on the timetable."""

    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="sessions")
    venue = models.ForeignKey(Venue, on_delete=models.PROTECT, related_name="sessions")
    day = models.PositiveSmallIntegerField(choices=DAY_CHOICES)
    start_time = models.TimeField()
    end_time = models.TimeField()
    notes = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["day", "start_time"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(day__gte=0, day__lte=4),
                name="timetable_day_monday_to_friday",
            ),
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="timetable_end_after_start",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.course.code} · {self.get_day_display()} {self.time_label}"

    def full_clean(
        self,
        exclude=None,
        validate_unique=True,
        validate_constraints=True,
        *,
        allow_overlaps=False,
    ) -> None:
        self._allow_overlaps = allow_overlaps
        try:
            super().full_clean(
                exclude=exclude,
                validate_unique=validate_unique,
                validate_constraints=validate_constraints,
            )
        finally:
            del self._allow_overlaps

    def clean(self) -> None:
        errors: dict[str, str] = {}

        if self.day not in dict(DAY_CHOICES):
            errors["day"] = "Choose Monday to Friday."

        if self.start_time and self.end_time:
            if self.end_time <= self.start_time:
                errors["end_time"] = "The end time must be after the start time."
            elif self.start_time < GRID_START or self.end_time > GRID_END:
                errors["start_time"] = (
                    "Classes must fit inside the teaching day, 07:00 to 20:00."
                )

        if not errors and not getattr(self, "_allow_overlaps", False):
            conflicts = self.conflicts()
            if conflicts:
                clash = conflicts[0]
                errors["start_time"] = (
                    "This session overlaps "
                    f"{clash.course.code} on {clash.get_day_display()} "
                    f"({clash.time_label}) in {clash.venue.name}. "
                    "Adjust the time or remove the other session first."
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError({"end_time": "The end time must be after the start time."})
        return super().save(*args, **kwargs)

    def conflicts(self):
        """Return other sessions sharing any part of this time slot."""
        if self.day is None or not self.start_time or not self.end_time:
            return TimetableSession.objects.none()
        return (
            TimetableSession.objects.filter(
                day=self.day,
                start_time__lt=self.end_time,
                end_time__gt=self.start_time,
            )
            .exclude(pk=self.pk)
            .select_related("course", "venue")
            .order_by("start_time")
        )

    @property
    def time_label(self) -> str:
        time_format = (
            "%H:%M:%S"
            if self.start_time.second or self.end_time.second
            else "%H:%M"
        )
        return f"{self.start_time:{time_format}}–{self.end_time:{time_format}}"

    @property
    def duration_minutes(self) -> float:
        start = (
            self.start_time.hour * 3600
            + self.start_time.minute * 60
            + self.start_time.second
            + self.start_time.microsecond / 1_000_000
        )
        end = (
            self.end_time.hour * 3600
            + self.end_time.minute * 60
            + self.end_time.second
            + self.end_time.microsecond / 1_000_000
        )
        return max(end - start, 0) / 60

    @property
    def duration_hours(self) -> float:
        return self.duration_minutes / 60


class AcademicEvent(models.Model):
    """A dated academic commitment: CAT, test, assignment, exam or deadline."""

    title = models.CharField(max_length=180)
    event_type = models.CharField(
        max_length=20,
        choices=EVENT_TYPE_CHOICES,
        default="other",
    )
    course = models.ForeignKey(
        Course,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="events",
    )
    date = models.DateField()
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    location = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "start_time", "title"]

    def __str__(self) -> str:
        return f"{self.title} · {self.date:%d %b %Y}"

    def clean(self) -> None:
        errors: dict[str, str] = {}
        if not self.title.strip():
            errors["title"] = "Enter a title."
        if self.end_time and not self.start_time:
            errors["start_time"] = "Add a start time before an end time."
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            errors["end_time"] = "The end time must be after the start time."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.title = self.title.strip()
        return super().save(*args, **kwargs)

    @property
    def type_label(self) -> str:
        return self.get_event_type_display()

    @property
    def time_label(self) -> str:
        if self.start_time and self.end_time:
            return f"{self.start_time:%H:%M}–{self.end_time:%H:%M}"
        if self.start_time:
            return f"{self.start_time:%H:%M}"
        return "All day"

    @property
    def is_deadline(self) -> bool:
        return self.event_type == "deadline"
