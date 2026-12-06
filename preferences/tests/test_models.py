"""Tests for the user preference model and its settings forms."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import TestCase

from notifications.models import NotificationPreference

from ..forms import ProfileForm
from ..models import (
    LANDING_DASHBOARD,
    LANDING_TASKS,
    THEME_AZURE,
    THEME_CREAM,
    THEME_DARK,
    THEME_EMERALD,
    THEME_LIGHT,
    UserPreference,
    theme_mode,
)

User = get_user_model()


class UserPreferenceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="student", password="x")

    def test_for_user_creates_a_row_once(self):
        first = UserPreference.for_user(self.user)
        second = UserPreference.for_user(self.user)

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(UserPreference.objects.filter(user=self.user).count(), 1)

    def test_defaults(self):
        preference = UserPreference.for_user(self.user)

        self.assertEqual(preference.theme, THEME_DARK)
        self.assertEqual(preference.default_timezone, "Africa/Dar_es_Salaam")
        self.assertEqual(preference.default_task_priority, "medium")
        self.assertEqual(preference.default_task_status, "not_started")
        self.assertTrue(preference.show_completed_tasks)
        self.assertEqual(preference.default_landing_page, LANDING_DASHBOARD)

    def test_get_for_user_does_not_create_a_row(self):
        self.assertIsNone(UserPreference.get_for_user(self.user))
        self.assertFalse(UserPreference.objects.exists())

    def test_get_for_user_returns_none_for_anonymous_and_none(self):
        self.assertIsNone(UserPreference.get_for_user(None))
        self.assertIsNone(UserPreference.get_for_user(AnonymousUser()))

    def test_get_for_user_returns_the_existing_row(self):
        preference = UserPreference.for_user(self.user)

        self.assertEqual(UserPreference.get_for_user(self.user), preference)

    def test_theme_label_and_is_light(self):
        preference = UserPreference.for_user(self.user)

        preference.theme = THEME_LIGHT
        self.assertEqual(preference.theme_label, "Light")
        self.assertTrue(preference.is_light)

        preference.theme = THEME_DARK
        self.assertEqual(preference.theme_label, "Dark")
        self.assertFalse(preference.is_light)

    def test_colour_appearances_belong_to_a_family(self):
        preference = UserPreference.for_user(self.user)

        for value in (THEME_CREAM, THEME_AZURE, THEME_EMERALD):
            with self.subTest(value=value):
                preference.theme = value
                self.assertTrue(preference.is_light)
                self.assertEqual(preference.theme_mode, "light")

        preference.theme = THEME_DARK
        self.assertEqual(preference.theme_mode, "dark")

    def test_theme_mode_helper_falls_back_to_dark(self):
        self.assertEqual(theme_mode("not-a-theme"), "dark")

    def test_landing_url_name(self):
        preference = UserPreference.for_user(self.user)

        self.assertEqual(preference.landing_url_name, "dashboard:home")

        preference.default_landing_page = LANDING_TASKS
        self.assertEqual(preference.landing_url_name, "tasks:home")


class AcademicDefaultsSeedNotificationsTests(TestCase):
    def test_notification_preference_is_seeded_from_academic_defaults(self):
        user = User.objects.create_user(username="student", password="x")
        UserPreference.objects.create(
            user=user,
            default_timezone="Africa/Nairobi",
            default_study_reminder_minutes=45,
        )

        notification_pref = NotificationPreference.for_user(user)

        self.assertEqual(notification_pref.timezone, "Africa/Nairobi")
        self.assertEqual(notification_pref.study_lead_minutes, 45)

    def test_without_academic_defaults_the_deployment_default_applies(self):
        user = User.objects.create_user(username="student", password="x")

        notification_pref = NotificationPreference.for_user(user)

        self.assertEqual(notification_pref.timezone, "Africa/Dar_es_Salaam")


class ProfileFormTests(TestCase):
    def test_email_clash_is_rejected(self):
        User.objects.create_user(username="one", email="taken@example.com", password="x")
        user = User.objects.create_user(username="two", password="x")

        form = ProfileForm(
            {"first_name": "Two", "last_name": "", "email": "Taken@Example.com"},
            instance=user,
        )

        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_keeping_your_own_email_is_allowed(self):
        user = User.objects.create_user(
            username="one", email="me@example.com", password="x"
        )

        form = ProfileForm(
            {"first_name": "Me", "last_name": "", "email": "me@example.com"},
            instance=user,
        )

        self.assertTrue(form.is_valid(), form.errors)
