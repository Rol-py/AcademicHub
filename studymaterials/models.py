"""Study materials: colourful shortcuts to resources kept in Google Drive.

Academic Hub stores only the name the student chose and the link they pasted. It
never calls the Drive API, uploads files, or follows the link on the server; the
card simply opens the saved URL in a new browser tab.
"""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import models

from .validators import validate_google_drive_url

#: A coordinated set of readable accent colours. The matching CSS lives in
#: ``static/css/app.css`` under ``.material-card--*``.
CARD_COLOR_CHOICES = (
    ("indigo", "Indigo"),
    ("teal", "Teal"),
    ("violet", "Violet"),
    ("amber", "Amber"),
    ("rose", "Rose"),
    ("emerald", "Emerald"),
    ("sky", "Sky"),
    ("orange", "Orange"),
)

CARD_COLORS = tuple(code for code, _label in CARD_COLOR_CHOICES)


class StudyMaterial(models.Model):
    """One named card linking to a file or folder on Google Drive."""

    name = models.CharField(max_length=160, help_text="The name shown on the card.")
    drive_url = models.URLField(
        max_length=500,
        validators=[validate_google_drive_url],
        help_text="A copied link to a file or folder on Google Drive.",
    )
    color = models.CharField(
        max_length=16,
        choices=CARD_COLOR_CHOICES,
        default="indigo",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "pk"]

    def __str__(self) -> str:
        return self.name

    @classmethod
    def suggest_color(cls) -> str:
        """Return the least-used palette colour, so new cards stay distinct."""

        used = dict(
            cls.objects.values_list("color").annotate(total=models.Count("color"))
        )
        return min(
            CARD_COLORS,
            key=lambda color: (used.get(color, 0), CARD_COLORS.index(color)),
        )

    @property
    def color_css(self) -> str:
        """A safe class suffix, even for a row written before this palette existed."""

        return self.color if self.color in CARD_COLORS else "indigo"

    def clean(self) -> None:
        self.name = " ".join((self.name or "").split())
        self.drive_url = (self.drive_url or "").strip()
        errors: dict[str, str] = {}
        if not self.name:
            errors["name"] = "Enter a name for this material."
        if not self.drive_url:
            errors["drive_url"] = "Paste a Google Drive link."
        if self.color not in CARD_COLORS:
            self.color = "indigo"
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.name = " ".join((self.name or "").split())
        self.drive_url = (self.drive_url or "").strip()
        if self.color not in CARD_COLORS:
            self.color = "indigo"
        return super().save(*args, **kwargs)
