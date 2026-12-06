"""Views for the Settings surface.

Five sections are offered, each backed by a real, effective setting:

* Profile — the display name and email on the account.
* Appearance — one of five colour appearances (Dark, Light, Cream, Azure,
  Emerald), previewed live and saved to the account.
* Notifications — a summary that hands off to the notification pages.
* Academic — timezone and reminder/task defaults.
* Application — display choices that change the workspace.

The theme also has a small JSON endpoint so the quick topbar toggle can persist
the choice to the account, not only to the browser.
"""

from __future__ import annotations

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import PasswordChangeView
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from notifications import push
from notifications.models import DeviceSubscription, NotificationPreference

from .forms import (
    AcademicPreferenceForm,
    AppearanceForm,
    ApplicationPreferenceForm,
    ProfileForm,
)
from .models import THEMES, THEME_CHOICES, UserPreference

VALID_THEMES = {value for value, _label in THEME_CHOICES}


def _read_json(request) -> dict:
    if not request.body:
        return {}
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------


@login_required
def home(request):
    """Account and profile details."""

    preference = UserPreference.for_user(request.user)
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your profile has been updated.")
        return redirect("preferences:home")

    return render(
        request,
        "preferences/profile.html",
        {
            "settings_tab": "profile",
            "form": form,
            "preference": preference,
        },
    )


class AcademicPasswordChangeView(PasswordChangeView):
    """Change the account password using Django's built-in flow."""

    template_name = "preferences/password.html"
    success_url = reverse_lazy("preferences:password")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["settings_tab"] = "password"
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Your password has been changed.")
        return response


# ---------------------------------------------------------------------------
# Appearance
# ---------------------------------------------------------------------------


@login_required
def appearance(request):
    """Choose the workspace colour appearance."""

    preference = UserPreference.for_user(request.user)
    form = AppearanceForm(request.POST or None, instance=preference)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Appearance saved. The theme applies immediately.")
        return redirect("preferences:appearance")

    return render(
        request,
        "preferences/appearance.html",
        {
            "settings_tab": "appearance",
            "form": form,
            "preference": preference,
            "themes": THEMES,
        },
    )


@login_required
@require_POST
def theme(request):
    """Persist the theme chosen by the quick topbar toggle."""

    value = (_read_json(request).get("theme") or "").strip()
    if value not in VALID_THEMES:
        return JsonResponse(
            {"ok": False, "error": "Unknown theme."},
            status=400,
        )

    preference = UserPreference.for_user(request.user)
    if preference.theme != value:
        preference.theme = value
        preference.save(update_fields=["theme", "updated_at"])

    return JsonResponse({"ok": True, "theme": value})


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


@login_required
def notifications(request):
    """A summary of reminder settings with links to the full pages."""

    preference = NotificationPreference.objects.filter(user=request.user).first()
    device_count = DeviceSubscription.objects.filter(
        user=request.user, is_active=True
    ).count()

    categories = []
    if preference is not None:
        for field, label in (
            ("lecture_reminders", "Lecture reminders"),
            ("study_reminders", "Study-session reminders"),
            ("assignment_reminders", "Assignment deadlines"),
            ("exam_reminders", "CAT and examination reminders"),
            ("cr_followup_reminders", "CR follow-up reminders"),
            ("personal_task_reminders", "Personal task reminders"),
            ("morning_briefing", "Morning briefing"),
            ("evening_review", "Evening review"),
        ):
            categories.append({"label": label, "enabled": getattr(preference, field)})

    return render(
        request,
        "preferences/notifications.html",
        {
            "settings_tab": "notifications",
            "preference": preference,
            "categories": categories,
            "device_count": device_count,
            "push_ready": push.vapid_configured(),
        },
    )


# ---------------------------------------------------------------------------
# Academic
# ---------------------------------------------------------------------------


@login_required
def academic(request):
    """Timezone and reminder/task defaults."""

    preference = UserPreference.for_user(request.user)
    form = AcademicPreferenceForm(request.POST or None, instance=preference)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(
            request,
            "Academic preferences saved. They apply to new reminders and tasks.",
        )
        return redirect("preferences:academic")

    return render(
        request,
        "preferences/academic.html",
        {
            "settings_tab": "academic",
            "form": form,
            "preference": preference,
        },
    )


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------


@login_required
def application(request):
    """Display choices that change what the workspace shows."""

    preference = UserPreference.for_user(request.user)
    form = ApplicationPreferenceForm(request.POST or None, instance=preference)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Application preferences saved.")
        return redirect("preferences:application")

    return render(
        request,
        "preferences/application.html",
        {
            "settings_tab": "application",
            "form": form,
            "preference": preference,
        },
    )
