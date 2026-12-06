"""Unit tests for the Phase 5 notification models.

These cover the behaviour the rest of the system relies on: preference
defaults, quiet-hour maths, device labels and the delivery bookkeeping that
keeps the history auditable.
"""

from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone

from notifications.models import (
    CATEGORY_LECTURE,
    DELIVERY_SUCCESS,
    DeviceSubscription,
    Notification,
    NotificationDelivery,
    NotificationPreference,
    default_timezone,
)

User = get_user_model()

EAT = ZoneInfo("Africa/Dar_es_Salaam")


def eat(year, month, day, hour, minute=0) -> datetime:
    return timezone.make_aware(datetime(year, month, day, hour, minute), EAT)


class PreferenceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="student", password="x")

    def test_for_user_creates_once_and_is_idempotent(self):
        first = NotificationPreference.for_user(self.user)
        second = NotificationPreference.for_user(self.user)

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(NotificationPreference.objects.count(), 1)
        self.assertEqual(first.timezone, default_timezone())

    def test_defaults_match_the_documented_behaviour(self):
        pref = NotificationPreference.for_user(self.user)

        self.assertTrue(pref.push_enabled)
        self.assertTrue(pref.lecture_reminders)
        self.assertTrue(pref.morning_briefing)
        self.assertFalse(pref.quiet_hours_enabled)
        self.assertEqual(pref.lecture_lead_minutes, 15)
        self.assertEqual(pref.assignment_lead_hours, 24)
        self.assertEqual(pref.exam_lead_hours, 48)

    def test_default_timezone_is_east_africa_time(self):
        self.assertEqual(default_timezone(), "Africa/Dar_es_Salaam")

    # Quiet hours ---------------------------------------------------------

    def test_quiet_hours_disabled_never_matches(self):
        pref = NotificationPreference.for_user(self.user)

        self.assertFalse(pref.is_within_quiet_hours(eat(2026, 11, 16, 23, 30)))

    def test_quiet_hours_spanning_midnight(self):
        pref = NotificationPreference.for_user(self.user)
        pref.quiet_hours_enabled = True
        pref.quiet_hours_start = time(22, 0)
        pref.quiet_hours_end = time(7, 0)

        self.assertTrue(pref.is_within_quiet_hours(eat(2026, 11, 16, 23, 0)))
        self.assertTrue(pref.is_within_quiet_hours(eat(2026, 11, 17, 3, 0)))
        self.assertFalse(pref.is_within_quiet_hours(eat(2026, 11, 17, 7, 0)))
        self.assertFalse(pref.is_within_quiet_hours(eat(2026, 11, 16, 12, 0)))

    def test_quiet_hours_within_a_single_day(self):
        pref = NotificationPreference.for_user(self.user)
        pref.quiet_hours_enabled = True
        pref.quiet_hours_start = time(9, 0)
        pref.quiet_hours_end = time(17, 0)

        self.assertTrue(pref.is_within_quiet_hours(eat(2026, 11, 16, 10, 0)))
        self.assertFalse(pref.is_within_quiet_hours(eat(2026, 11, 16, 8, 0)))
        self.assertFalse(pref.is_within_quiet_hours(eat(2026, 11, 16, 17, 0)))

    def test_quiet_hours_end_at_defers_to_the_same_morning(self):
        pref = NotificationPreference.for_user(self.user)
        pref.quiet_hours_start = time(22, 0)
        pref.quiet_hours_end = time(7, 0)

        end = pref.quiet_hours_end_at(eat(2026, 11, 17, 3, 0))

        self.assertEqual(end.hour, 7)
        self.assertEqual(end.day, 17)
        self.assertEqual(end.tzinfo, EAT)

    def test_quiet_hours_end_at_rolls_forward_from_the_evening(self):
        pref = NotificationPreference.for_user(self.user)
        pref.quiet_hours_start = time(22, 0)
        pref.quiet_hours_end = time(7, 0)

        end = pref.quiet_hours_end_at(eat(2026, 11, 16, 23, 30))

        self.assertEqual(end.hour, 7)
        self.assertEqual(end.day, 17)

    # Validation ----------------------------------------------------------

    def test_clean_rejects_an_unknown_timezone(self):
        pref = NotificationPreference.for_user(self.user)
        pref.timezone = "Mars/Olympus_Mons"

        with self.assertRaises(ValidationError) as ctx:
            pref.clean()

        self.assertIn("timezone", ctx.exception.message_dict)

    def test_clean_rejects_identical_quiet_hours_when_enabled(self):
        pref = NotificationPreference.for_user(self.user)
        pref.quiet_hours_enabled = True
        pref.quiet_hours_start = time(22, 0)
        pref.quiet_hours_end = time(22, 0)

        with self.assertRaises(ValidationError) as ctx:
            pref.clean()

        self.assertIn("quiet_hours_end", ctx.exception.message_dict)

    def test_clean_rejects_excessive_leads(self):
        pref = NotificationPreference.for_user(self.user)
        pref.lecture_lead_minutes = 500

        with self.assertRaises(ValidationError) as ctx:
            pref.clean()

        self.assertIn("lecture_lead_minutes", ctx.exception.message_dict)

    def test_clean_accepts_valid_values(self):
        pref = NotificationPreference.for_user(self.user)
        pref.quiet_hours_enabled = True

        pref.clean()  # Should not raise.

    def test_tzinfo_falls_back_when_the_stored_zone_is_invalid(self):
        pref = NotificationPreference.for_user(self.user)
        pref.timezone = "Nowhere/Special"

        self.assertEqual(str(pref.tzinfo()), default_timezone())


class DeviceSubscriptionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="student", password="x")

    def make_device(self, **overrides):
        data = {
            "user": self.user,
            "endpoint": "https://fcm.googleapis.com/fcm/send/abc123",
            "p256dh": "public-key",
            "auth": "auth-secret",
        }
        data.update(overrides)
        return DeviceSubscription.objects.create(**data)

    def test_display_label_prefers_the_friendly_name(self):
        device = self.make_device(device_label="Pixel 8")

        self.assertEqual(device.display_label, "Pixel 8")

    def test_display_label_falls_back_to_the_endpoint_host(self):
        device = self.make_device()

        self.assertEqual(device.short_endpoint, "fcm.googleapis.com")
        self.assertEqual(device.display_label, "fcm.googleapis.com")

    def test_subscription_info_shape(self):
        device = self.make_device()

        info = device.subscription_info()

        self.assertEqual(info["endpoint"], device.endpoint)
        self.assertEqual(info["keys"]["p256dh"], "public-key")
        self.assertEqual(info["keys"]["auth"], "auth-secret")

    def test_deactivate_records_the_reason(self):
        device = self.make_device()

        device.deactivate("Expired at the push service.")

        device.refresh_from_db()
        self.assertFalse(device.is_active)
        self.assertEqual(device.last_error, "Expired at the push service.")

    def test_clean_rejects_blank_credentials(self):
        device = DeviceSubscription(user=self.user, endpoint="", p256dh="", auth="")

        with self.assertRaises(ValidationError) as ctx:
            device.clean()

        self.assertEqual(
            set(ctx.exception.message_dict),
            {"endpoint", "p256dh", "auth"},
        )

    def test_endpoint_is_unique(self):
        self.make_device()

        with self.assertRaises(IntegrityError):
            self.make_device(p256dh="other", auth="other")


class NotificationModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="student", password="x")

    def make_notification(self, **overrides):
        data = {
            "user": self.user,
            "category": CATEGORY_LECTURE,
            "title": "EE321 starts at 08:00",
            "body": "Electrical Machines II in Lab 2.",
            "url": "/timetable/1/edit/",
            "dedupe_key": "lecture:1:2026-11-16:15",
            "scheduled_for": timezone.now(),
        }
        data.update(overrides)
        return Notification.objects.create(**data)

    def test_labels_and_flags(self):
        notification = self.make_notification()

        self.assertEqual(notification.category_label, "Lecture reminder")
        self.assertEqual(notification.status_label, "Pending")
        self.assertTrue(notification.is_pending)
        self.assertFalse(notification.is_sent)
        self.assertTrue(notification.is_unread)

    def test_get_absolute_url_points_at_the_detail_page(self):
        notification = self.make_notification()

        self.assertEqual(
            notification.get_absolute_url(),
            f"/notifications/{notification.pk}/",
        )

    def test_mark_read_then_unread_round_trip(self):
        notification = self.make_notification()

        notification.mark_read()
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)
        self.assertIsNotNone(notification.read_at)

        notification.mark_unread()
        notification.refresh_from_db()
        self.assertFalse(notification.is_read)
        self.assertIsNone(notification.read_at)

    def test_dedupe_key_is_unique(self):
        self.make_notification()

        with self.assertRaises(IntegrityError):
            self.make_notification()

    def test_delivery_summary_counts_each_status(self):
        notification = self.make_notification()
        for index, status in enumerate(
            ["success", "success", "failed", "expired"]
        ):
            device = DeviceSubscription.objects.create(
                user=self.user,
                endpoint=f"https://push.example.com/{index}",
                p256dh="k",
                auth="a",
            )
            NotificationDelivery.objects.create(
                notification=notification,
                subscription=device,
                status=status,
            )

        self.assertEqual(
            notification.delivery_summary,
            {"success": 2, "failed": 1, "expired": 1, "pending": 0},
        )

    def test_one_delivery_row_per_device(self):
        notification = self.make_notification()
        device = DeviceSubscription.objects.create(
            user=self.user,
            endpoint="https://push.example.com/one",
            p256dh="k",
            auth="a",
        )
        NotificationDelivery.objects.create(
            notification=notification, subscription=device, status=DELIVERY_SUCCESS
        )

        with self.assertRaises(IntegrityError):
            NotificationDelivery.objects.create(
                notification=notification, subscription=device
            )
