"""Tests for the Settings surface: profile, appearance, academic and application."""

from __future__ import annotations

import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from notifications.models import NotificationPreference

from ..models import THEME_AZURE, THEME_CREAM, THEME_DARK, THEME_LIGHT, UserPreference

User = get_user_model()

PASSWORD = "Phase7-Demo-Pass-2026"


class SettingsViewTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="student",
            password=PASSWORD,
            first_name="Aarav",
            email="aarav@example.com",
        )

    def setUp(self):
        self.client.force_login(self.user)


class AccessTests(SettingsViewTestCase):
    def test_every_settings_page_requires_login(self):
        names = [
            "preferences:home",
            "preferences:appearance",
            "preferences:notifications",
            "preferences:academic",
            "preferences:application",
            "preferences:password",
        ]
        self.client.logout()

        for name in names:
            with self.subTest(name=name):
                response = self.client.get(reverse(name))

                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse("accounts:login")))

    def test_theme_endpoint_requires_login(self):
        self.client.logout()

        response = self.client.post(
            reverse("preferences:theme"),
            data=json.dumps({"theme": "light"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 302)

    def test_theme_endpoint_requires_post(self):
        response = self.client.get(reverse("preferences:theme"))

        self.assertEqual(response.status_code, 405)


class ProfileViewTests(SettingsViewTestCase):
    def test_profile_page_renders(self):
        response = self.client.get(reverse("preferences:home"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "preferences/profile.html")

    def test_updating_the_profile(self):
        response = self.client.post(
            reverse("preferences:home"),
            {"first_name": "Amina", "last_name": "Yusuf", "email": "amina@example.com"},
        )

        self.user.refresh_from_db()
        self.assertRedirects(response, reverse("preferences:home"))
        self.assertEqual(self.user.first_name, "Amina")
        self.assertEqual(self.user.last_name, "Yusuf")
        self.assertEqual(self.user.email, "amina@example.com")

    def test_a_clashing_email_is_rejected(self):
        User.objects.create_user(username="other", email="other@example.com", password="x")

        response = self.client.post(
            reverse("preferences:home"),
            {"first_name": "Aarav", "last_name": "", "email": "other@example.com"},
        )

        self.user.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.user.email, "aarav@example.com")


class AppearanceViewTests(SettingsViewTestCase):
    def test_appearance_page_renders(self):
        response = self.client.get(reverse("preferences:appearance"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "preferences/appearance.html")

    def test_appearance_page_lists_all_five_appearances(self):
        response = self.client.get(reverse("preferences:appearance"))

        values = [theme["value"] for theme in response.context["themes"]]
        self.assertEqual(values, ["dark", "light", "cream", "azure", "emerald"])

    def test_saving_a_theme_persists_it(self):
        response = self.client.post(
            reverse("preferences:appearance"), {"theme": THEME_LIGHT}
        )

        preference = UserPreference.objects.get(user=self.user)
        self.assertRedirects(response, reverse("preferences:appearance"))
        self.assertEqual(preference.theme, THEME_LIGHT)

    def test_saving_a_colour_appearance_persists_it(self):
        response = self.client.post(
            reverse("preferences:appearance"), {"theme": THEME_CREAM}
        )

        self.assertRedirects(response, reverse("preferences:appearance"))
        self.assertEqual(
            UserPreference.objects.get(user=self.user).theme, THEME_CREAM
        )

    def test_an_invalid_theme_is_rejected(self):
        response = self.client.post(
            reverse("preferences:appearance"), {"theme": "neon"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("theme", response.context["form"].errors)
        self.assertEqual(
            UserPreference.objects.get(user=self.user).theme, THEME_DARK
        )


class ThemeEndpointTests(SettingsViewTestCase):
    def post_theme(self, value):
        return self.client.post(
            reverse("preferences:theme"),
            data=json.dumps({"theme": value}),
            content_type="application/json",
        )

    def test_valid_theme_is_saved_and_acknowledged(self):
        response = self.post_theme(THEME_DARK)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ok": True, "theme": THEME_DARK})
        self.assertEqual(UserPreference.objects.get(user=self.user).theme, THEME_DARK)

    def test_colour_appearance_is_saved_and_acknowledged(self):
        response = self.post_theme(THEME_AZURE)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ok": True, "theme": THEME_AZURE})
        self.assertEqual(UserPreference.objects.get(user=self.user).theme, THEME_AZURE)

    def test_the_retired_system_value_is_rejected(self):
        response = self.post_theme("system")

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])

    def test_unknown_theme_is_rejected_with_400(self):
        response = self.post_theme("neon")

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])

    def test_malformed_body_is_rejected(self):
        response = self.client.post(
            reverse("preferences:theme"),
            data="{not json",
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)


class AcademicViewTests(SettingsViewTestCase):
    def test_academic_page_renders(self):
        response = self.client.get(reverse("preferences:academic"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "preferences/academic.html")

    def test_saving_academic_defaults(self):
        response = self.client.post(
            reverse("preferences:academic"),
            {
                "default_timezone": "Africa/Nairobi",
                "default_study_reminder_minutes": 45,
                "default_task_priority": "high",
                "default_task_status": "in_progress",
            },
        )

        preference = UserPreference.objects.get(user=self.user)
        self.assertRedirects(response, reverse("preferences:academic"))
        self.assertEqual(preference.default_timezone, "Africa/Nairobi")
        self.assertEqual(preference.default_study_reminder_minutes, 45)
        self.assertEqual(preference.default_task_priority, "high")

    def test_academic_defaults_seed_a_new_notification_preference(self):
        self.client.post(
            reverse("preferences:academic"),
            {
                "default_timezone": "Africa/Nairobi",
                "default_study_reminder_minutes": 50,
                "default_task_priority": "medium",
                "default_task_status": "not_started",
            },
        )

        notification_pref = NotificationPreference.for_user(self.user)

        self.assertEqual(notification_pref.timezone, "Africa/Nairobi")
        self.assertEqual(notification_pref.study_lead_minutes, 50)


class ApplicationViewTests(SettingsViewTestCase):
    def test_application_page_renders(self):
        response = self.client.get(reverse("preferences:application"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "preferences/application.html")

    def test_saving_application_preferences(self):
        response = self.client.post(
            reverse("preferences:application"),
            {"default_landing_page": "tasks"},
        )

        preference = UserPreference.objects.get(user=self.user)
        self.assertRedirects(response, reverse("preferences:application"))
        self.assertEqual(preference.default_landing_page, "tasks")
        # An unchecked checkbox is absent from the payload.
        self.assertFalse(preference.show_completed_tasks)

    def test_landing_preference_is_honoured_after_sign_in(self):
        UserPreference.objects.create(user=self.user, default_landing_page="tasks")
        self.client.logout()

        response = self.client.post(
            reverse("accounts:login"),
            {"username": "student", "password": PASSWORD},
        )

        self.assertRedirects(response, reverse("tasks:home"))


class NotificationsSummaryTests(SettingsViewTestCase):
    def test_summary_renders_without_a_preference_row(self):
        response = self.client.get(reverse("preferences:notifications"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "preferences/notifications.html")
        self.assertEqual(response.context["categories"], [])

    def test_summary_lists_categories_when_a_row_exists(self):
        NotificationPreference.for_user(self.user)

        response = self.client.get(reverse("preferences:notifications"))

        labels = [category["label"] for category in response.context["categories"]]
        self.assertIn("Personal task reminders", labels)
        self.assertIn("Morning briefing", labels)


class PasswordChangeTests(SettingsViewTestCase):
    def test_password_page_renders(self):
        response = self.client.get(reverse("preferences:password"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "preferences/password.html")

    def test_changing_the_password(self):
        response = self.client.post(
            reverse("preferences:password"),
            {
                "old_password": PASSWORD,
                "new_password1": "Phase7-New-Pass-2026",
                "new_password2": "Phase7-New-Pass-2026",
            },
        )

        self.assertRedirects(response, reverse("preferences:password"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Phase7-New-Pass-2026"))

    def test_wrong_current_password_is_rejected(self):
        response = self.client.post(
            reverse("preferences:password"),
            {
                "old_password": "not-the-password",
                "new_password1": "Phase7-New-Pass-2026",
                "new_password2": "Phase7-New-Pass-2026",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))
