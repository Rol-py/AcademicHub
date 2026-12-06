"""Phase 6 models: the evening daily review.

Analytics itself stores nothing. Every figure on the analytics dashboard is
computed from records that the timetable, calendar, planner and journal already
own, so the numbers can never drift away from the underlying data.

The one new table is :class:`DailyReview`, the free-text reflection written
during the evening review. It is personal, so it is owned by a user and unique
per user and day.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

#: The free-text fields of a review, in the order they are asked.
REVIEW_FIELDS = ("planned", "completed", "missed", "learned", "improve", "tomorrow")

#: The prompt shown above each field on the review page.
REVIEW_PROMPTS = {
    "planned": "What did you plan?",
    "completed": "What did you complete?",
    "missed": "What did you miss?",
    "learned": "What did you learn?",
    "improve": "What do you need to improve?",
    "tomorrow": "What should be prioritised tomorrow?",
}

#: Short labels used in lists and summaries.
REVIEW_LABELS = {
    "planned": "Planned",
    "completed": "Completed",
    "missed": "Missed",
    "learned": "Learned",
    "improve": "To improve",
    "tomorrow": "Tomorrow",
}


class DailyReview(models.Model):
    """One evening review for one user on one day."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="daily_reviews",
    )
    date = models.DateField(default=timezone.localdate)
    planned = models.TextField(
        blank=True,
        help_text="What you set out to do today.",
    )
    completed = models.TextField(
        blank=True,
        help_text="What you actually finished.",
    )
    missed = models.TextField(
        blank=True,
        help_text="What slipped, and why.",
    )
    learned = models.TextField(
        blank=True,
        help_text="What you learned today.",
    )
    improve = models.TextField(
        blank=True,
        help_text="What you would do differently next time.",
    )
    tomorrow = models.TextField(
        blank=True,
        help_text="What deserves your attention tomorrow.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "date"],
                name="analytics_one_review_per_user_per_day",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "-date"]),
        ]

    def __str__(self) -> str:
        return f"Review · {self.date:%d %b %Y}"

    @property
    def has_content(self) -> bool:
        """Whether any prompt was answered."""

        return any((getattr(self, field) or "").strip() for field in REVIEW_FIELDS)

    @property
    def filled_count(self) -> int:
        """How many of the six prompts were answered."""

        return sum(
            1 for field in REVIEW_FIELDS if (getattr(self, field) or "").strip()
        )

    @property
    def entries(self) -> list[dict]:
        """Answered prompts as ``{field, label, prompt, answer}`` rows."""

        rows = []
        for field in REVIEW_FIELDS:
            answer = (getattr(self, field) or "").strip()
            if answer:
                rows.append(
                    {
                        "field": field,
                        "label": REVIEW_LABELS[field],
                        "prompt": REVIEW_PROMPTS[field],
                        "answer": answer,
                    }
                )
        return rows
