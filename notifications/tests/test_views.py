"""Integration tests for the notification views, push endpoints and PWA routes."""

from __future__ import annotations

import json
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from notifications.models import (
    STATUS_PENDING,
    STATUS_SENT,
    STATUS_SKIPPED,
    CATEGORY_EXAM,
    CATEGORY_LECTURE,
    CATEGORY_TEST,
    DeviceSubscription,
    Notification,
    NotificationPreference,
)
from notifications.push import PushResult

User = get_user_model()

EAT = ZoneInfo("Africa/Dar_es_Salaam")

VAPID = dict(PUSH_VAPID_PUBLIC_KEY="test-public", PUSH_VAPID_PRIVATE_KEY="test-private")


def eat(year, month, day, hour, minute=0) -> datetime:
    return timezone.make_aware(datetime(year, month, day, hour, minute), EAT)


class NotificationViewTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="student", password="x")
        cls.other = User.objects.create_user(username="other", password="x")

    def setUp(self):
        self.client.force_login(self.user)
        self.now = eat(2026, 11, 16, 8, 0)
        self._counter = 0

    # Helpers ------------------------------------------------------------

    def make_notification(self, **overrides):
        self._counter += 1
        data = {
            "user": self.user,
            "category": CATEGORY_LECTURE,
            "title": f"Reminder {self._counter}",
            "body": "Body text",
            "url": "/timetable/1/edit/",
            "dedupe_key": f"n:{self._counter}",
            "scheduled_for": self.now,
            "status": STATUS_PENDING,
        }
        data.update(overrides)
        return Notification.objects.create(**data)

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

    def preference_payload(self, **overrides):
        payload = {
            "push_enabled": "on",
            "timezone": "Africa/Dar_es_Salaam",
            "lecture_reminders": "on",
            "study_reminders": "on",
            "assignment_reminders": "on",
            "exam_reminders": "on",
            "cr_followup_reminders": "on",
            "personal_task_reminders": "on",
            "morning_briefing": "on",
            "evening_review": "on",
            "morning_briefing_time": "06:30",
            "evening_review_time": "21:00",
            "lecture_lead_minutes": "15",
            "study_lead_minutes": "10",
            "assignment_lead_hours": "24",
            "exam_lead_hours": "48",
            "cr_followup_lead_days": "1",
            "personal_task_lead_minutes": "30",
            "quiet_hours_start": "22:00",
            "quiet_hours_end": "07:00",
        }
        payload.update(overrides)
        return payload

    # History ------------------------------------------------------------

    def test_history_requires_login(self):
        self.client.logout()

        response = self.client.get(reverse("notifications:list"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response.url)

    def test_history_lists_the_users_own_notifications(self):
        mine = self.make_notification(title="Lecture reminder")
        self.make_notification(user=self.other, title="Someone else")

        response = self.client.get(reverse("notifications:list"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "notifications/notification_list.html")
        self.assertIn(mine, response.context["notifications"])
        titles = [n.title for n in response.context["notifications"]]
        self.assertNotIn("Someone else", titles)

    def test_history_filters_by_status_and_category(self):
        sent = self.make_notification(status=STATUS_SENT, is_read=True)
        pending = self.make_notification(category=CATEGORY_EXAM)

        response = self.client.get(reverse("notifications:list"), {"status": "sent"})
        self.assertEqual(list(response.context["notifications"]), [sent])

        response = self.client.get(reverse("notifications:list"), {"category": CATEGORY_EXAM})
        self.assertEqual(list(response.context["notifications"]), [pending])

        response = self.client.get(reverse("notifications:list"), {"unread": "1"})
        self.assertIn(pending, response.context["notifications"])
        self.assertNotIn(sent, response.context["notifications"])

    def test_history_search_matches_title_and_body(self):
        match = self.make_notification(title="Special lecture", body="")
        self.make_notification(title="Other", body="Nothing here")

        response = self.client.get(reverse("notifications:list"), {"q": "Special"})

        self.assertEqual(list(response.context["notifications"]), [match])

    def test_detail_marks_the_notification_read(self):
        notification = self.make_notification()

        response = self.client.get(
            reverse("notifications:detail", args=[notification.pk])
        )

        self.assertEqual(response.status_code, 200)
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)
        self.assertIsNotNone(notification.read_at)

    def test_detail_is_scoped_to_the_owner(self):
        foreign = self.make_notification(user=self.other)

        response = self.client.get(reverse("notifications:detail", args=[foreign.pk]))

        self.assertEqual(response.status_code, 404)

    def test_mark_read_and_unread_endpoints(self):
        notification = self.make_notification()

        self.client.post(reverse("notifications:read", args=[notification.pk]))
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

        self.client.post(reverse("notifications:unread", args=[notification.pk]))
        notification.refresh_from_db()
        self.assertFalse(notification.is_read)

    def test_mark_all_read(self):
        self.make_notification()
        self.make_notification()

        response = self.client.post(reverse("notifications:read_all"))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            Notification.objects.filter(user=self.user, is_read=False).count(), 0
        )

    # Preferences --------------------------------------------------------

    def test_preferences_page_renders(self):
        response = self.client.get(reverse("notifications:preferences"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "notifications/preferences.html")
        self.assertIn("form", response.context)

    def test_preferences_post_saves(self):
        payload = self.preference_payload(
            timezone="Africa/Nairobi",
            quiet_hours_enabled="on",
        )
        payload.pop("lecture_reminders")

        response = self.client.post(reverse("notifications:preferences"), payload)

        self.assertRedirects(response, reverse("notifications:preferences"))
        pref = NotificationPreference.objects.get(user=self.user)
        self.assertEqual(pref.timezone, "Africa/Nairobi")
        self.assertTrue(pref.quiet_hours_enabled)
        self.assertFalse(pref.lecture_reminders)

    def test_preferences_post_rejects_an_unknown_timezone(self):
        payload = self.preference_payload(timezone="Mars/Phobos")

        response = self.client.post(reverse("notifications:preferences"), payload)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors["timezone"])

    # Devices ------------------------------------------------------------

    def test_devices_page_lists_subscriptions(self):
        self.make_device()

        response = self.client.get(reverse("notifications:devices"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "notifications/devices.html")
        self.assertEqual(response.context["active_count"], 1)

    def test_subscribe_creates_a_device(self):
        payload = {
            "endpoint": "https://fcm.googleapis.com/fcm/send/abc",
            "keys": {"p256dh": "p", "auth": "a"},
        }

        response = self.client.post(
            reverse("notifications:subscribe"),
            data=json.dumps(payload),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["created"])
        self.assertTrue(
            DeviceSubscription.objects.filter(user=self.user, endpoint=payload["endpoint"]).exists()
        )

    def test_subscribe_is_idempotent_and_reactivates(self):
        device = self.make_device(is_active=False, p256dh="old")
        payload = {
            "endpoint": device.endpoint,
            "keys": {"p256dh": "new", "auth": "fresh"},
        }

        response = self.client.post(
            reverse("notifications:subscribe"),
            data=json.dumps(payload),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["created"])
        device.refresh_from_db()
        self.assertTrue(device.is_active)
        self.assertEqual(device.p256dh, "new")
        self.assertEqual(DeviceSubscription.objects.count(), 1)

    def test_subscribe_rejects_incomplete_payload(self):
        response = self.client.post(
            reverse("notifications:subscribe"),
            data=json.dumps({"endpoint": "https://example.com/x"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])

    def test_unsubscribe_deactivates(self):
        device = self.make_device()

        response = self.client.post(
            reverse("notifications:unsubscribe"),
            data=json.dumps({"endpoint": device.endpoint}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        device.refresh_from_db()
        self.assertFalse(device.is_active)

    def test_vapid_key_endpoint(self):
        response = self.client.get(reverse("notifications:vapid_key"))

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("key", data)
        self.assertIn("configured", data)

    def test_device_rename(self):
        device = self.make_device()

        response = self.client.post(
            reverse("notifications:device_rename", args=[device.pk]),
            {"device_label": "Work laptop"},
        )

        self.assertRedirects(response, reverse("notifications:devices"))
        device.refresh_from_db()
        self.assertEqual(device.display_label, "Work laptop")

    def test_device_deactivate_and_activate(self):
        device = self.make_device()

        self.client.post(reverse("notifications:device_deactivate", args=[device.pk]))
        device.refresh_from_db()
        self.assertFalse(device.is_active)

        self.client.post(reverse("notifications:device_activate", args=[device.pk]))
        device.refresh_from_db()
        self.assertTrue(device.is_active)

    def test_device_delete(self):
        device = self.make_device()

        self.client.post(reverse("notifications:device_delete", args=[device.pk]))

        self.assertFalse(DeviceSubscription.objects.filter(pk=device.pk).exists())

    def test_devices_are_scoped_to_the_owner(self):
        foreign = self.make_device(user=self.other)

        response = self.client.post(
            reverse("notifications:device_deactivate", args=[foreign.pk])
        )

        self.assertEqual(response.status_code, 404)

    # Test push ----------------------------------------------------------

    def test_test_push_without_a_device_reports_a_skip(self):
        response = self.client.post(reverse("notifications:test_push"))

        self.assertRedirects(response, reverse("notifications:devices"))
        notification = Notification.objects.get(user=self.user, category=CATEGORY_TEST)
        self.assertEqual(notification.status, STATUS_SKIPPED)

    @override_settings(**VAPID)
    @mock.patch("notifications.push.send_web_push")
    def test_test_push_delivers_when_a_device_exists(self, send):
        send.return_value = PushResult(ok=True, status=201)
        self.make_device()

        self.client.post(reverse("notifications:test_push"))

        notification = Notification.objects.get(user=self.user, category=CATEGORY_TEST)
        self.assertEqual(notification.status, STATUS_SENT)

    # Navigation badge ---------------------------------------------------

    def test_dashboard_badge_counts_unread_notifications(self):
        self.make_notification()
        self.make_notification()
        self.make_notification(is_read=True)

        response = self.client.get(reverse("dashboard:home"))

        self.assertEqual(response.context["unread_notification_count"], 2)


class PwaRouteTests(TestCase):
    """The manifest, service worker and offline page are public by design."""

    def test_manifest_is_served_as_json(self):
        response = self.client.get(reverse("notifications:manifest"))

        self.assertEqual(response.status_code, 200)
        self.assertIn("application/json", response["Content-Type"])
        data = response.json()
        self.assertEqual(data["short_name"], "Academic Hub")
        self.assertEqual(data["start_url"], "/")
        self.assertEqual(len(data["icons"]), 3)

    def test_service_worker_is_served_from_the_root_scope(self):
        response = self.client.get(reverse("notifications:service_worker"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Service-Worker-Allowed"], "/")
        self.assertIn("application/javascript", response["Content-Type"])
        body = response.content.decode()
        self.assertIn(f"academic-hub-{settings.APP_VERSION}", body)
        self.assertIn("addEventListener(\"push\"", body)

    def test_service_worker_version_busts_and_refreshes_static_assets(self):
        response = self.client.get(reverse("notifications:service_worker"))
        body = response.content.decode()

        # The precache list and the runtime strategy both carry the version, and
        # static assets are network-first so a theme update is never pinned.
        self.assertIn(f'const ASSET_VERSION = "{settings.APP_VERSION}"', body)
        self.assertIn('app.css?v=" + ASSET_VERSION', body)
        self.assertIn('app.js?v=" + ASSET_VERSION', body)
        self.assertIn("fetch(request)", body)

    def test_offline_page_renders_without_login(self):
        response = self.client.get(reverse("notifications:offline"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "You are offline")

    def test_healthz_reports_ok(self):
        response = self.client.get(reverse("notifications:healthz"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"ok")

    def test_bare_health_alias_reports_ok(self):
        # External uptime monitors probe ``/health``; it must not 404 or redirect.
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"ok")
