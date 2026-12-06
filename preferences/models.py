"""Per-user preferences for appearance, academics and the application.

Three groups of settings live here, each deliberately small:

* **Appearance** — one of five colour appearances (Dark, Light, Cream, Azure,
  Emerald). The chosen palette is applied before the first paint, and the
  topbar toggle switches between the light and dark families.
* **Academic** — the timezone and study-reminder defaults used when a new
  notification preference is created, plus the defaults applied to a new task.
* **Application** — display choices that change what the workspace shows.

Every setting is read back by the code that acts on it, so a saved value always
has a visible effect. Nothing here is a placeholder.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models

from notifications.models import COMMON_TIMEZONES
from tasks.models import PRIORITY_CHOICES, TASK_STATUS_CHOICES

# ---------------------------------------------------------------------------
# Choices
# ---------------------------------------------------------------------------

THEME_DARK = "dark"
THEME_LIGHT = "light"
THEME_CREAM = "cream"
THEME_AZURE = "azure"
THEME_EMERALD = "emerald"

#: The five colour appearances offered in Settings → Appearance.
THEME_CHOICES = (
    (THEME_DARK, "Dark"),
    (THEME_LIGHT, "Light"),
    (THEME_CREAM, "Cream"),
    (THEME_AZURE, "Azure"),
    (THEME_EMERALD, "Emerald"),
)

#: Which family each appearance belongs to. The topbar toggle moves between
#: the two families, so it can flip "cream" to "dark" and back to "light".
THEME_MODES = {
    THEME_DARK: "dark",
    THEME_LIGHT: "light",
    THEME_CREAM: "light",
    THEME_AZURE: "light",
    THEME_EMERALD: "light",
}

#: Presentation metadata for the appearance picker. ``swatches`` are the four
#: colours shown on each preview card: background, surface, accent, accent two.
THEMES = (
    {
        "value": THEME_DARK,
        "label": "Dark",
        "mode": "dark",
        "description": "The original low-light workspace — deep navy with calm indigo.",
        "swatches": ("#070b12", "#101a27", "#8b9cff", "#3dd6c4"),
    },
    {
        "value": THEME_LIGHT,
        "label": "Light",
        "mode": "light",
        "description": "A bright, high-contrast surface for daytime use.",
        "swatches": ("#f3f5fa", "#ffffff", "#4f46e5", "#0d9488"),
    },
    {
        "value": THEME_CREAM,
        "label": "Cream",
        "mode": "light",
        "description": "Warm cream paper with modern brown and caramel accents.",
        "swatches": ("#faf6ef", "#fffdf8", "#8a5a2b", "#c08552"),
    },
    {
        "value": THEME_AZURE,
        "label": "Azure",
        "mode": "light",
        "description": "A crisp, futuristic blue with a cool cyan glow.",
        "swatches": ("#eef4ff", "#ffffff", "#2563eb", "#06b6d4"),
    },
    {
        "value": THEME_EMERALD,
        "label": "Emerald",
        "mode": "light",
        "description": "Fresh and modern, with deep emerald and mint accents.",
        "swatches": ("#f0f7f2", "#ffffff", "#047857", "#10b981"),
    },
)


def theme_mode(value: str) -> str:
    """Return the ``light``/``dark`` family for a theme value."""

    return THEME_MODES.get(value, "dark")

LANDING_DASHBOARD = "dashboard"
LANDING_TASKS = "tasks"

LANDING_CHOICES = (
    (LANDING_DASHBOARD, "Dashboard"),
    (LANDING_TASKS, "Tasks and projects"),
)

#: Defaults for a brand-new preference row.
DEFAULT_STUDY_REMINDER_MINUTES = 30


def default_timezone() -> str:
    """Return the deployment's default timezone, as a string."""

    return getattr(settings, "NOTIFICATION_DEFAULT_TIMEZONE", settings.TIME_ZONE)


class UserPreference(models.Model):
    """One row per user, created on first use rather than on sign-up."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="preferences",
    )

    # -- Appearance ---------------------------------------------------------
    theme = models.CharField(
        max_length=16,
        choices=THEME_CHOICES,
        default=THEME_DARK,
        help_text="The workspace colour appearance.",
    )

    # -- Academic -----------------------------------------------------------
    default_timezone = models.CharField(
        max_length=64,
        choices=COMMON_TIMEZONES,
        default=default_timezone,
        help_text="Used to seed new reminder settings.",
    )
    default_study_reminder_minutes = models.PositiveSmallIntegerField(
        default=DEFAULT_STUDY_REMINDER_MINUTES,
        help_text="How many minutes before a study block a reminder should fire.",
    )
    default_task_priority = models.CharField(
        max_length=10,
        choices=PRIORITY_CHOICES,
        default="medium",
        help_text="Pre-selected when you create a new task.",
    )
    default_task_status = models.CharField(
        max_length=20,
        choices=TASK_STATUS_CHOICES,
        default="not_started",
        help_text="Pre-selected when you create a new task.",
    )

    # -- Application --------------------------------------------------------
    show_completed_tasks = models.BooleanField(
        default=True,
        help_text="Show completed tasks in the task list by default.",
    )
    default_landing_page = models.CharField(
        max_length=20,
        choices=LANDING_CHOICES,
        default=LANDING_DASHBOARD,
        help_text="Where signing in takes you.",
    )

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "user preference"
        verbose_name_plural = "user preferences"

    def __str__(self) -> str:
        return f"Preferences for {self.user}"

    # ------------------------------------------------------------------
    # Access
    # ------------------------------------------------------------------

    @classmethod
    def for_user(cls, user) -> "UserPreference":
        """Return the user's preferences, creating a default row if needed."""

        preference, _ = cls.objects.get_or_create(user=user)
        return preference

    @classmethod
    def get_for_user(cls, user):
        """Return the user's preferences without creating a row, or ``None``."""

        if user is None or not getattr(user, "is_authenticated", False):
            return None
        return cls.objects.filter(user=user).first()

    # ------------------------------------------------------------------
    # Helpers used by other apps
    # ------------------------------------------------------------------

    @property
    def theme_label(self) -> str:
        return self.get_theme_display()

    @property
    def theme_mode(self) -> str:
        """Return ``"light"`` or ``"dark"`` for the chosen appearance."""

        return theme_mode(self.theme)

    @property
    def is_light(self) -> bool:
        return self.theme_mode == "light"

    @property
    def landing_url_name(self) -> str:
        if self.default_landing_page == LANDING_TASKS:
            return "tasks:home"
        return "dashboard:home"
