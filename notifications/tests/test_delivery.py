"""Tests for reminder creation, delivery, retries and reporting.

Network calls are never made: ``send_web_push`` is patched so every delivery
path (success, transient failure, expired subscription) is exercised
deterministically. VAPID configuration is set explicitly so the tests do not
depend on the developer's local ``.env``.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from io import StringIO
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from notifications import services
from notifications.models import (
    DELIVERY_EXPIRED,
    DELIVERY_FAILED,
    DELIVERY_SUCCESS,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENT,
    STATUS_SKIPPED,
    CATEGORY_TEST,
    DeviceSubscription,
    Notification,
    NotificationDelivery,
    NotificationPreference,
)
from notifications.push import PushResult

User = get_user_model()

EAT = ZoneInfo("Africa/Dar_es_Salaam")

VAPID = dict(PUSH_VAPID_PUBLIC_KEY="test-public", PUSH_VAPID_PRIVATE_KEY="test-private")


def eat(year, month, day, hour, minute=0) -> datetime:
    return timezone.make_aware(datetime(year, month, day, hour, minute), EAT)


class DeliveryTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="student", password="x")

    def setUp(self):
        self.pref = NotificationPreference.for_user(self.user)
        self.now = eat(2026, 11, 16, 8, 0)
        self._counter = 0

    def make_device(self, **overrides):
        data = {
            "user": self.user,
            "endpoint": "https://fcm.googleapis.com/fcm/send/device-1",
            "p256dh": "public-key",
            "auth": "auth-secret",
            "device_label": "Pixel 8",
        }
        data.update(overrides)
        return DeviceSubscription.objects.create(**data)

    def make_notification(self, **overrides):
        self._counter += 1
        data = {
            "user": self.user,
            "category": CATEGORY_TEST,
            "title": "Test reminder",
            "body": "Body",
            "url": "/notifications/",
            "dedupe_key": f"test:{self._counter}",
            "scheduled_for": self.now,
            "status": STATUS_PENDING,
        }
        data.update(overrides)
        return Notification.objects.create(**data)

    # Skipped paths -------------------------------------------------------

    def test_push_disabled_skips_without_touching_devices(self):
        self.pref.push_enabled = False
        self.pref.save(update_fields=["push_enabled"])
        self.make_device()
        notification = self.make_notification()

        outcome = services.deliver_notification(notification, now=self.now)

        self.assertEqual(outcome["status"], STATUS_SKIPPED)
        notification.refresh_from_db()
        self.assertEqual(notification.status, STATUS_SKIPPED)
        self.assertIn("switched off", notification.last_error)
        self.assertEqual(NotificationDelivery.objects.count(), 0)

    @override_settings(PUSH_VAPID_PUBLIC_KEY="", PUSH_VAPID_PRIVATE_KEY="")
    def test_missing_vapid_keys_are_reported_honestly(self):
        self.make_device()
        notification = self.make_notification()

        outcome = services.deliver_notification(notification, now=self.now)

        self.assertEqual(outcome["status"], STATUS_SKIPPED)
        notification.refresh_from_db()
        self.assertIn("VAPID", notification.last_error)
        self.assertEqual(NotificationDelivery.objects.count(), 0)

    @override_settings(**VAPID)
    def test_no_devices_skips_and_says_so(self):
        notification = self.make_notification()

        outcome = services.deliver_notification(notification, now=self.now)

        self.assertEqual(outcome["status"], STATUS_SKIPPED)
        notification.refresh_from_db()
        self.assertIn("No active device", notification.last_error)

    # Success -------------------------------------------------------------

    @override_settings(**VAPID)
    @mock.patch("notifications.push.send_web_push")
    def test_successful_delivery_marks_sent(self, send):
        send.return_value = PushResult(ok=True, status=201)
        device = self.make_device()
        notification = self.make_notification()

        outcome = services.deliver_notification(notification, now=self.now)

        self.assertEqual(outcome["status"], STATUS_SENT)
        self.assertEqual(outcome["delivered"], 1)
        notification.refresh_from_db()
        self.assertEqual(notification.status, STATUS_SENT)
        self.assertEqual(notification.attempts, 1)
        self.assertIsNotNone(notification.sent_at)

        delivery = NotificationDelivery.objects.get()
        self.assertEqual(delivery.status, DELIVERY_SUCCESS)
        self.assertEqual(delivery.http_status, 201)
        device.refresh_from_db()
        self.assertEqual(device.last_success_at, self.now)
        self.assertEqual(device.failure_count, 0)

    @override_settings(**VAPID)
    @mock.patch("notifications.push.send_web_push")
    def test_payload_carries_the_destination_and_dedupe_tag(self, send):
        send.return_value = PushResult(ok=True, status=201)
        self.make_device()
        notification = self.make_notification(url="/planner/7/")

        services.deliver_notification(notification, now=self.now)

        payload = send.call_args.kwargs.get("payload") or send.call_args.args[1]
        self.assertEqual(payload["url"], "/planner/7/")
        self.assertEqual(payload["tag"], notification.dedupe_key)
        self.assertEqual(payload["id"], notification.pk)

    # Failure and retry ---------------------------------------------------

    @override_settings(**VAPID, NOTIFICATION_MAX_ATTEMPTS=3)
    @mock.patch("notifications.push.send_web_push")
    def test_failed_delivery_retries_then_gives_up(self, send):
        send.return_value = PushResult(ok=False, status=500, error="push service error")
        device = self.make_device()
        notification = self.make_notification()

        first = services.deliver_notification(notification, now=self.now)
        self.assertEqual(first["status"], STATUS_PENDING)
        notification.refresh_from_db()
        self.assertEqual(notification.attempts, 1)
        device.refresh_from_db()
        self.assertEqual(device.failure_count, 1)

        services.deliver_notification(notification, now=self.now)
        second = services.deliver_notification(notification, now=self.now)

        self.assertEqual(second["status"], STATUS_FAILED)
        notification.refresh_from_db()
        self.assertEqual(notification.status, STATUS_FAILED)
        self.assertEqual(notification.attempts, 3)
        self.assertEqual(notification.deliveries.get().status, DELIVERY_FAILED)

    @override_settings(**VAPID)
    @mock.patch("notifications.push.send_web_push")
    def test_expired_subscription_is_deactivated(self, send):
        send.return_value = PushResult(ok=False, status=410, error="Gone", expired=True)
        device = self.make_device()
        notification = self.make_notification()

        outcome = services.deliver_notification(notification, now=self.now)

        self.assertEqual(outcome["expired"], 1)
        self.assertEqual(outcome["delivered"], 0)
        device.refresh_from_db()
        self.assertFalse(device.is_active)
        self.assertIn("expired", device.last_error.lower())
        self.assertEqual(
            notification.deliveries.get().status, DELIVERY_EXPIRED
        )

    @override_settings(**VAPID)
    @mock.patch("notifications.push.send_web_push")
    def test_partial_success_across_devices_counts_as_sent(self, send):
        send.side_effect = [
            PushResult(ok=True, status=201),
            PushResult(ok=False, status=500, error="boom"),
        ]
        self.make_device()
        self.make_device(endpoint="https://fcm.googleapis.com/fcm/send/device-2")
        notification = self.make_notification()

        outcome = services.deliver_notification(notification, now=self.now)

        self.assertEqual(outcome["status"], STATUS_SENT)
        self.assertEqual(outcome["delivered"], 1)
        self.assertEqual(NotificationDelivery.objects.count(), 2)

    # deliver_due ---------------------------------------------------------

    @override_settings(**VAPID)
    @mock.patch("notifications.push.send_web_push")
    def test_deliver_due_only_sends_pending_and_due(self, send):
        send.return_value = PushResult(ok=True, status=201)
        self.make_device()
        due = self.make_notification(scheduled_for=self.now - timedelta(minutes=5))
        self.make_notification(scheduled_for=self.now + timedelta(hours=5))
        self.make_notification(status=STATUS_SENT)

        summary = services.deliver_due(now=self.now)

        self.assertEqual(summary["processed"], 1)
        self.assertEqual(summary["sent"], 1)
        due.refresh_from_db()
        self.assertEqual(due.status, STATUS_SENT)

    # Reporting -----------------------------------------------------------

    def test_mark_all_read_and_unread_count(self):
        self.make_notification()
        self.make_notification(dedupe_key="other")
        self.make_notification(dedupe_key="read", is_read=True)

        self.assertEqual(services.unread_count(self.user), 2)
        changed = services.mark_all_read(self.user)
        self.assertEqual(changed, 2)
        self.assertEqual(services.unread_count(self.user), 0)

    def test_dashboard_summary_reports_counts_and_readiness(self):
        self.make_notification()
        self.make_device()

        summary = services.dashboard_summary(self.user)

        self.assertEqual(summary["notification_counts"]["total"], 1)
        self.assertEqual(summary["unread_notification_count"], 1)
        self.assertEqual(summary["device_count"], 1)
        self.assertEqual(len(summary["recent_notifications"]), 1)


class CollectionTestCase(TestCase):
    """Collection and duplicate prevention, with no timetable noise."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="student", password="x")

    def setUp(self):
        NotificationPreference.for_user(self.user)
        self.now = eat(2026, 11, 16, 8, 0)

    def test_collection_creates_then_prevents_duplicates(self):
        first = services.collect_reminders(now=self.now, user=self.user)
        self.assertGreater(first["created"], 0)
        self.assertEqual(Notification.objects.count(), first["created"])

        second = services.collect_reminders(now=self.now, user=self.user)

        self.assertEqual(second["created"], 0)
        self.assertEqual(second["duplicates_prevented"], first["created"])
        self.assertEqual(Notification.objects.count(), first["created"])

    def test_dry_run_creates_nothing(self):
        summary = services.collect_reminders(now=self.now, user=self.user, dry_run=True)

        self.assertGreater(summary["candidates"], 0)
        self.assertEqual(summary["created"], 0)
        self.assertEqual(Notification.objects.count(), 0)

    def test_create_test_notification_is_queued(self):
        notification = services.create_test_notification(self.user, now=self.now)

        self.assertEqual(notification.category, CATEGORY_TEST)
        self.assertEqual(notification.status, STATUS_PENDING)
        self.assertEqual(notification.user, self.user)

    def test_run_scheduler_reports_collect_and_deliver(self):
        summary = services.run_scheduler(now=self.now, user=self.user)

        self.assertIn("collect", summary)
        self.assertIn("deliver", summary)
        self.assertGreater(summary["collect"]["created"], 0)
        # The Monday briefing is already due at 08:00, so it is attempted now
        # and skipped because no device is subscribed in this test.
        self.assertGreaterEqual(summary["deliver"]["processed"], 1)
        self.assertGreaterEqual(summary["deliver"]["skipped"], 1)


class ManagementCommandTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="student", password="x")

    def test_dry_run_reports_without_writing(self):
        out = StringIO()

        call_command(
            "run_notification_scheduler",
            "--user",
            "student",
            "--dry-run",
            stdout=out,
        )

        self.assertIn("(dry run)", out.getvalue())
        self.assertEqual(Notification.objects.count(), 0)

    def test_real_pass_creates_reminders(self):
        out = StringIO()

        call_command(
            "run_notification_scheduler",
            "--user",
            "student",
            "--no-deliver",
            stdout=out,
        )

        self.assertGreater(Notification.objects.count(), 0)
        self.assertIn("collect:", out.getvalue())

    def test_unknown_user_is_rejected(self):
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            call_command("run_notification_scheduler", "--user", "nobody")
