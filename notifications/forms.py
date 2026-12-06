"""Forms for notification preferences and device management."""

from __future__ import annotations

from django import forms

from academics.forms import StyledFormMixin

from .models import COMMON_TIMEZONES, DeviceSubscription, NotificationPreference


class NotificationPreferenceForm(StyledFormMixin, forms.ModelForm):
    """Everything a user can configure about their reminders."""

    class Meta:
        model = NotificationPreference
        fields = (
            "push_enabled",
            "timezone",
            "lecture_reminders",
            "study_reminders",
            "assignment_reminders",
            "exam_reminders",
            "cr_followup_reminders",
            "personal_task_reminders",
            "morning_briefing",
            "evening_review",
            "morning_briefing_time",
            "evening_review_time",
            "lecture_lead_minutes",
            "study_lead_minutes",
            "assignment_lead_hours",
            "exam_lead_hours",
            "cr_followup_lead_days",
            "personal_task_lead_minutes",
            "quiet_hours_enabled",
            "quiet_hours_start",
            "quiet_hours_end",
        )
        widgets = {
            "morning_briefing_time": forms.TimeInput(
                format="%H:%M", attrs={"type": "time"}
            ),
            "evening_review_time": forms.TimeInput(
                format="%H:%M", attrs={"type": "time"}
            ),
            "quiet_hours_start": forms.TimeInput(
                format="%H:%M", attrs={"type": "time"}
            ),
            "quiet_hours_end": forms.TimeInput(
                format="%H:%M", attrs={"type": "time"}
            ),
        }
        labels = {
            "push_enabled": "Enable push delivery",
            "lecture_reminders": "Lecture reminders",
            "study_reminders": "Study-session reminders",
            "assignment_reminders": "Assignment deadlines",
            "exam_reminders": "CAT and examination reminders",
            "cr_followup_reminders": "CR follow-up reminders",
            "personal_task_reminders": "Personal task reminders",
            "morning_briefing": "Morning briefing",
            "evening_review": "Evening review",
        }
        help_texts = {
            "push_enabled": (
                "Turn every push notification off without changing the "
                "individual switches below."
            ),
            "timezone": "Reminders and quiet hours are calculated in this timezone.",
            "morning_briefing_time": "Local time for the daily summary.",
            "evening_review_time": "Local time for the daily review.",
            "quiet_hours_start": "Reminders that fall inside quiet hours wait until the end.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["timezone"].choices = COMMON_TIMEZONES
        self.fields["timezone"].widget.attrs["class"] = "input input--select"
        for name in ("morning_briefing_time", "evening_review_time"):
            self.fields[name].help_text = (
                "Local time for the daily summary." if "morning" in name
                else "Local time for the daily review."
            )
        # Numeric inputs get friendly bounds.
        bounds = {
            "lecture_lead_minutes": (0, 240),
            "study_lead_minutes": (0, 240),
            "personal_task_lead_minutes": (0, 240),
            "assignment_lead_hours": (1, 336),
            "exam_lead_hours": (1, 336),
            "cr_followup_lead_days": (0, 30),
        }
        for name, (low, high) in bounds.items():
            self.fields[name].widget.attrs.update(
                {"min": low, "max": high, "step": 1, "inputmode": "numeric"}
            )


class DeviceSubscriptionForm(StyledFormMixin, forms.ModelForm):
    """Rename a device so the subscription list stays readable."""

    class Meta:
        model = DeviceSubscription
        fields = ("device_label",)
        widgets = {
            "device_label": forms.TextInput(
                attrs={"placeholder": "e.g. Pixel 8 or Work laptop"}
            )
        }
