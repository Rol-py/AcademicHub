"""Phase 5 models: notification preferences, device subscriptions, history.

The design separates four concerns:

* :class:`NotificationPreference` — one row per user, holding what they want
  to be reminded about, when, and in which timezone.
* :class:`DeviceSubscription` — one row per browser/device push subscription.
* :class:`Notification` — a logical reminder. It is created by the scheduler
  before it is delivered, so the in-app history is complete even when push
  delivery fails or no device is registered.
* :class:`NotificationDelivery` — one row per ``Notification`` x device, so
  delivery and failure are tracked per device.

Notifications are never deleted by delivery. A failed or skipped reminder stays
in the history with its reason, which is what makes the system auditable.
"""

from __future__ import annotations

from datetime import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone

# ---------------------------------------------------------------------------
# Categories and statuses
# ---------------------------------------------------------------------------

CATEGORY_LECTURE = "lecture"
CATEGORY_STUDY = "study_session"
CATEGORY_ASSIGNMENT = "assignment"
CATEGORY_EXAM = "exam"
CATEGORY_CR_FOLLOWUP = "cr_followup"
CATEGORY_PERSONAL_TASK = "personal_task"
CATEGORY_MORNING_BRIEFING = "morning_briefing"
CATEGORY_EVENING_REVIEW = "evening_review"
CATEGORY_TEST = "test"
CATEGORY_SYSTEM = "system"

CATEGORY_CHOICES = (
    (CATEGORY_LECTURE, "Lecture reminder"),
    (CATEGORY_STUDY, "Study-session reminder"),
    (CATEGORY_ASSIGNMENT, "Assignment deadline"),
    (CATEGORY_EXAM, "CAT or examination"),
    (CATEGORY_CR_FOLLOWUP, "CR follow-up"),
    (CATEGORY_PERSONAL_TASK, "Personal task"),
    (CATEGORY_MORNING_BRIEFING, "Morning briefing"),
    (CATEGORY_EVENING_REVIEW, "Evening review"),
    (CATEGORY_TEST, "Test notification"),
    (CATEGORY_SYSTEM, "System"),
)

#: Categories a user can switch on or off from the preferences page.
TUNABLE_CATEGORIES = (
    CATEGORY_LECTURE,
    CATEGORY_STUDY,
    CATEGORY_ASSIGNMENT,
    CATEGORY_EXAM,
    CATEGORY_CR_FOLLOWUP,
    CATEGORY_PERSONAL_TASK,
    CATEGORY_MORNING_BRIEFING,
    CATEGORY_EVENING_REVIEW,
)

STATUS_PENDING = "pending"
STATUS_SENT = "sent"
STATUS_FAILED = "failed"
STATUS_SKIPPED = "skipped"
STATUS_CANCELLED = "cancelled"

STATUS_CHOICES = (
    (STATUS_PENDING, "Pending"),
    (STATUS_SENT, "Sent"),
    (STATUS_FAILED, "Failed"),
    (STATUS_SKIPPED, "Skipped"),
    (STATUS_CANCELLED, "Cancelled"),
)

DELIVERY_PENDING = "pending"
DELIVERY_SUCCESS = "success"
DELIVERY_FAILED = "failed"
DELIVERY_EXPIRED = "expired"

DELIVERY_STATUS_CHOICES = (
    (DELIVERY_PENDING, "Pending"),
    (DELIVERY_SUCCESS, "Delivered"),
    (DELIVERY_FAILED, "Failed"),
    (DELIVERY_EXPIRED, "Subscription expired"),
)

#: A small, honest list of timezones offered in the UI. The stored value is
#: validated against the system timezone database, so any valid zone works.
COMMON_TIMEZONES = (
    ("Africa/Dar_es_Salaam", "Africa/Dar_es_Salaam (EAT, UTC+3)"),
    ("Africa/Nairobi", "Africa/Nairobi (EAT, UTC+3)"),
    ("Africa/Kampala", "Africa/Kampala (EAT, UTC+3)"),
    ("Africa/Addis_Ababa", "Africa/Addis_Ababa (EAT, UTC+3)"),
    ("Africa/Kigali", "Africa/Kigali (CAT, UTC+2)"),
    ("Africa/Lusaka", "Africa/Lusaka (CAT, UTC+2)"),
    ("Africa/Johannesburg", "Africa/Johannesburg (SAST, UTC+2)"),
    ("Africa/Lagos", "Africa/Lagos (WAT, UTC+1)"),
    ("Africa/Accra", "Africa/Accra (GMT)"),
    ("Africa/Cairo", "Africa/Cairo (EET, UTC+2)"),
    ("UTC", "UTC"),
    ("Europe/London", "Europe/London"),
    ("Europe/Berlin", "Europe/Berlin"),
    ("Asia/Dubai", "Asia/Dubai"),
    ("Asia/Kolkata", "Asia/Kolkata"),
    ("Asia/Singapore", "Asia/Singapore"),
    ("America/New_York", "America/New_York"),
    ("America/Chicago", "America/Chicago"),
    ("America/Los_Angeles", "America/Los_Angeles"),
    ("Australia/Sydney", "Australia/Sydney"),
)

DEFAULT_TIMEZONE = "Africa/Dar_es_Salaam"


def default_timezone() -> str:
    """Return the workspace default timezone, preferring the app setting."""

    configured = getattr(settings, "TIME_ZONE", None) or DEFAULT_TIMEZONE
    try:
        ZoneInfo(configured)
    except (ZoneInfoNotFoundError, ValueError):
        return DEFAULT_TIMEZONE
    return configured


# ---------------------------------------------------------------------------
# Preferences
# ---------------------------------------------------------------------------


class NotificationPreference(models.Model):
    """One notification-preferences row per user."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notification_preference",
    )
    timezone = models.CharField(
        max_length=64,
        choices=COMMON_TIMEZONES,
        default=DEFAULT_TIMEZONE,
        help_text="Timezone used to decide when reminders and quiet hours apply.",
    )

    push_enabled = models.BooleanField(
        default=True,
        help_text="Master switch. Turn off to stop all push delivery.",
    )

    lecture_reminders = models.BooleanField(default=True)
    study_reminders = models.BooleanField(default=True)
    assignment_reminders = models.BooleanField(default=True)
    exam_reminders = models.BooleanField(default=True)
    cr_followup_reminders = models.BooleanField(default=True)
    personal_task_reminders = models.BooleanField(default=True)
    morning_briefing = models.BooleanField(default=True)
    evening_review = models.BooleanField(default=True)

    morning_briefing_time = models.TimeField(default=time(6, 30))
    evening_review_time = models.TimeField(default=time(21, 0))

    lecture_lead_minutes = models.PositiveSmallIntegerField(
        default=15,
        help_text="Minutes before a lecture starts.",
    )
    study_lead_minutes = models.PositiveSmallIntegerField(
        default=10,
        help_text="Minutes before a study block starts.",
    )
    assignment_lead_hours = models.PositiveSmallIntegerField(
        default=24,
        help_text="Hours before an assignment deadline.",
    )
    exam_lead_hours = models.PositiveSmallIntegerField(
        default=48,
        help_text="Hours before a CAT or examination.",
    )
    cr_followup_lead_days = models.PositiveSmallIntegerField(
        default=1,
        help_text="Days before a CR follow-up date.",
    )
    personal_task_lead_minutes = models.PositiveSmallIntegerField(
        default=30,
        help_text="Minutes before a personal task starts.",
    )

    quiet_hours_enabled = models.BooleanField(default=False)
    quiet_hours_start = models.TimeField(default=time(22, 0))
    quiet_hours_end = models.TimeField(default=time(7, 0))

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "notification preference"
        verbose_name_plural = "notification preferences"

    def __str__(self) -> str:
        return f"Notification preferences for {self.user}"

    def clean(self) -> None:
        errors: dict[str, str] = {}
        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            errors["timezone"] = "Choose a valid IANA timezone, for example Africa/Dar_es_Salaam."
        if self.quiet_hours_enabled and self.quiet_hours_start == self.quiet_hours_end:
            errors["quiet_hours_end"] = (
                "Quiet hours must end at a different time from when they start."
            )
        for field in (
            "lecture_lead_minutes",
            "study_lead_minutes",
            "personal_task_lead_minutes",
        ):
            if getattr(self, field) and getattr(self, field) > 240:
                errors[field] = "Use 240 minutes or fewer."
        for field in ("assignment_lead_hours", "exam_lead_hours"):
            if getattr(self, field) and getattr(self, field) > 336:
                errors[field] = "Use 336 hours (two weeks) or fewer."
        if self.cr_followup_lead_days and self.cr_followup_lead_days > 30:
            errors["cr_followup_lead_days"] = "Use 30 days or fewer."
        if errors:
            raise ValidationError(errors)

    @classmethod
    def for_user(cls, user) -> "NotificationPreference":
        """Return the user's preferences, creating sensible defaults once.

        The defaults are seeded from the user's academic preferences (timezone
        and study lead time) so the Settings page genuinely drives what a new
        reminder row starts from.
        """

        defaults: dict = {"timezone": default_timezone()}
        academic = None
        try:
            from preferences.models import UserPreference

            academic = UserPreference.objects.filter(user=user).first()
        except Exception:  # pragma: no cover - preferences app always installed
            academic = None

        if academic is not None:
            if academic.default_timezone:
                defaults["timezone"] = academic.default_timezone
            if academic.default_study_reminder_minutes is not None:
                defaults["study_lead_minutes"] = (
                    academic.default_study_reminder_minutes
                )

        preference, _ = cls.objects.get_or_create(user=user, defaults=defaults)
        return preference

    def tzinfo(self) -> ZoneInfo:
        try:
            return ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            return ZoneInfo(default_timezone())

    def is_within_quiet_hours(self, moment) -> bool:
        """Return True when *moment* (an aware datetime) falls in quiet hours."""

        if not self.quiet_hours_enabled:
            return False
        local = moment.astimezone(self.tzinfo())
        current = local.time()
        start = self.quiet_hours_start
        end = self.quiet_hours_end
        if start == end:
            return False
        if start < end:
            return start <= current < end
        # Quiet hours span midnight, e.g. 22:00 → 07:00.
        return current >= start or current < end

    def quiet_hours_end_at(self, moment):
        """Return the next instant quiet hours end on or after *moment*."""

        local = moment.astimezone(self.tzinfo())
        end = self.quiet_hours_end
        candidate = local.replace(
            hour=end.hour, minute=end.minute, second=0, microsecond=0
        )
        if candidate <= local:
            from datetime import timedelta

            candidate = candidate + timedelta(days=1)
        return candidate


# ---------------------------------------------------------------------------
# Device subscriptions
# ---------------------------------------------------------------------------


class DeviceSubscription(models.Model):
    """One Web Push subscription belonging to a user's browser or device."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="device_subscriptions",
    )
    endpoint = models.URLField(max_length=600, unique=True)
    p256dh = models.CharField(max_length=255)
    auth = models.CharField(max_length=255)
    device_label = models.CharField(
        max_length=120,
        blank=True,
        help_text="A friendly name, for example 'Pixel 8' or 'Work laptop'.",
    )
    user_agent = models.CharField(max_length=300, blank=True)

    is_active = models.BooleanField(default=True)
    failure_count = models.PositiveIntegerField(default=0)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_failure_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["user", "is_active"]),
        ]

    def __str__(self) -> str:
        return self.display_label

    def clean(self) -> None:
        errors: dict[str, str] = {}
        if not (self.endpoint or "").strip():
            errors["endpoint"] = "A push endpoint is required."
        if not (self.p256dh or "").strip():
            errors["p256dh"] = "The subscription public key is required."
        if not (self.auth or "").strip():
            errors["auth"] = "The subscription auth secret is required."
        if errors:
            raise ValidationError(errors)

    @property
    def display_label(self) -> str:
        return self.device_label or self.short_endpoint

    @property
    def short_endpoint(self) -> str:
        endpoint = self.endpoint or ""
        host = endpoint.split("//", 1)[-1].split("/", 1)[0]
        return host or "Push device"

    def subscription_info(self) -> dict:
        return {
            "endpoint": self.endpoint,
            "keys": {"p256dh": self.p256dh, "auth": self.auth},
        }

    def deactivate(self, reason: str = "") -> None:
        self.is_active = False
        if reason:
            self.last_error = reason[:300]
        self.save(update_fields=["is_active", "last_error", "updated_at"])


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


class Notification(models.Model):
    """A logical reminder plus its delivery state."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES)
    title = models.CharField(max_length=180)
    body = models.TextField(blank=True)
    url = models.CharField(
        max_length=300,
        blank=True,
        help_text="In-app destination opened when the notification is clicked.",
    )
    dedupe_key = models.CharField(
        max_length=255,
        unique=True,
        help_text="Stable identity used to prevent duplicate reminders.",
    )
    source_type = models.CharField(max_length=60, blank=True)
    source_id = models.PositiveIntegerField(null=True, blank=True)

    scheduled_for = models.DateTimeField(
        help_text="When the reminder should fire (stored in UTC).",
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-scheduled_for", "-id"]
        indexes = [
            models.Index(fields=["user", "status", "scheduled_for"]),
            models.Index(fields=["user", "is_read"]),
        ]

    def __str__(self) -> str:
        return f"[{self.get_category_display()}] {self.title}"

    @property
    def category_label(self) -> str:
        return self.get_category_display()

    @property
    def status_label(self) -> str:
        return self.get_status_display()

    @property
    def is_pending(self) -> bool:
        return self.status == STATUS_PENDING

    @property
    def is_sent(self) -> bool:
        return self.status == STATUS_SENT

    @property
    def is_unread(self) -> bool:
        return not self.is_read

    @property
    def delivery_summary(self) -> dict:
        summary = {"success": 0, "failed": 0, "expired": 0, "pending": 0}
        for delivery in self.deliveries.all():
            if delivery.status in summary:
                summary[delivery.status] += 1
        return summary

    def mark_read(self) -> None:
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=["is_read", "read_at", "updated_at"])

    def mark_unread(self) -> None:
        if self.is_read:
            self.is_read = False
            self.read_at = None
            self.save(update_fields=["is_read", "read_at", "updated_at"])

    def get_absolute_url(self) -> str:
        return reverse("notifications:detail", args=[self.pk])


class NotificationDelivery(models.Model):
    """The delivery attempt for one notification on one device."""

    notification = models.ForeignKey(
        Notification,
        on_delete=models.CASCADE,
        related_name="deliveries",
    )
    subscription = models.ForeignKey(
        DeviceSubscription,
        on_delete=models.CASCADE,
        related_name="deliveries",
    )
    status = models.CharField(
        max_length=20, choices=DELIVERY_STATUS_CHOICES, default=DELIVERY_PENDING
    )
    attempts = models.PositiveIntegerField(default=0)
    http_status = models.PositiveIntegerField(null=True, blank=True)
    error = models.CharField(max_length=300, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["notification", "subscription"],
                name="notification_one_delivery_per_device",
            )
        ]

    def __str__(self) -> str:
        return f"{self.notification_id} → {self.subscription_id} ({self.status})"

    @property
    def status_label(self) -> str:
        return self.get_status_display()
