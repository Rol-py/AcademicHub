"""Forms for the Settings sections."""

from __future__ import annotations

from django import forms
from django.contrib.auth import get_user_model

from academics.forms import StyledFormMixin

from .models import UserPreference

User = get_user_model()


class ProfileForm(StyledFormMixin, forms.ModelForm):
    """Update the display name and contact email on the signed-in account."""

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email")
        widgets = {
            "first_name": forms.TextInput(
                attrs={"autocomplete": "given-name", "placeholder": "First name"}
            ),
            "last_name": forms.TextInput(
                attrs={"autocomplete": "family-name", "placeholder": "Last name"}
            ),
            "email": forms.EmailInput(
                attrs={"autocomplete": "email", "placeholder": "you@example.com"}
            ),
        }
        labels = {
            "first_name": "First name",
            "last_name": "Last name",
            "email": "Email address",
        }

    def clean_email(self) -> str:
        email = (self.cleaned_data.get("email") or "").strip()
        if not email:
            return email
        clashes = User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk)
        if clashes.exists():
            raise forms.ValidationError("Another account already uses this email.")
        return email


class AppearanceForm(StyledFormMixin, forms.ModelForm):
    """Choose the workspace colour appearance."""

    class Meta:
        model = UserPreference
        fields = ("theme",)
        widgets = {
            "theme": forms.RadioSelect(),
        }


class AcademicPreferenceForm(StyledFormMixin, forms.ModelForm):
    """Defaults for timezone, study reminders and new tasks."""

    class Meta:
        model = UserPreference
        fields = (
            "default_timezone",
            "default_study_reminder_minutes",
            "default_task_priority",
            "default_task_status",
        )
        widgets = {
            "default_study_reminder_minutes": forms.NumberInput(
                attrs={"min": 0, "max": 240, "step": 5, "inputmode": "numeric"}
            ),
        }
        labels = {
            "default_timezone": "Default timezone",
            "default_study_reminder_minutes": "Default study reminder lead time (minutes)",
            "default_task_priority": "Default task priority",
            "default_task_status": "Default task status",
        }
        help_texts = {
            "default_timezone": (
                "New reminder settings start from this timezone."
            ),
            "default_study_reminder_minutes": (
                "Used as the starting value when reminder settings are first created."
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["default_timezone"].widget.attrs["class"] = "input input--select"


class ApplicationPreferenceForm(StyledFormMixin, forms.ModelForm):
    """Display choices that change what the workspace shows."""

    class Meta:
        model = UserPreference
        fields = ("show_completed_tasks", "default_landing_page")
        labels = {
            "show_completed_tasks": "Show completed tasks by default",
            "default_landing_page": "Landing page after sign-in",
        }
        help_texts = {
            "show_completed_tasks": (
                "You can still filter for completed tasks at any time."
            ),
            "default_landing_page": "Where you are taken straight after signing in.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["default_landing_page"].widget.attrs["class"] = (
            "input input--select"
        )
