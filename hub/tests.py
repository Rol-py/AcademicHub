"""API tests for the Academic Hub personal management app.

The suite covers the behaviour the product depends on: token authentication,
per-user ownership isolation, input validation, status transitions that preserve
history, summary calculations, and the notification plumbing. External push
delivery is always mocked; no test talks to a real push service.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import (
    Goal,
    GoalStatusEvent,
    Idea,
    NotificationLog,
    PushSubscription,
    StudyMaterial,
    StudySession,
    Task,
    TimetableEntry,
    Transaction,
    UserSettings,
    WorkoutDay,
)
from .push import PushResult

User = get_user_model()


class ApiTestCase(APITestCase):
    """Base test case with two authenticated users and their tokens."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="amina", password="SecurePass123", first_name="Amina"
        )
        self.other = User.objects.create_user(
            username="baraka", password="SecurePass123"
        )
        self.token = Token.objects.create(user=self.user)
        self.other_token = Token.objects.create(user=self.other)
        self.authenticate(self.token)

    def authenticate(self, token):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def build(self, path):
        return f"/api{path}"


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------


class AuthenticationTests(ApiTestCase):
    def test_register_creates_token_and_settings(self):
        self.client.credentials()
        response = self.client.post(
            self.build("/auth/register/"),
            {
                "username": "neema",
                "password": "LongPassword123",
                "first_name": "Neema",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIn("token", response.data)
        self.assertEqual(response.data["user"]["username"], "neema")
        self.assertEqual(response.data["settings"]["theme"], "system")
        self.assertTrue(UserSettings.objects.filter(user__username="neema").exists())

    def test_register_rejects_short_credentials_and_duplicates(self):
        self.client.credentials()
        short = self.client.post(
            self.build("/auth/register/"),
            {"username": "ab", "password": "short"},
            format="json",
        )
        self.assertEqual(short.status_code, 400)
        self.assertIn("username", short.data)

        duplicate = self.client.post(
            self.build("/auth/register/"),
            {"username": "Amina", "password": "LongPassword123"},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 400)
        self.assertIn("username", duplicate.data)

    def test_login_me_and_logout(self):
        self.client.credentials()
        login = self.client.post(
            self.build("/auth/login/"),
            {"username": "amina", "password": "SecurePass123"},
            format="json",
        )
        self.assertEqual(login.status_code, 200, login.data)
        token = login.data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")

        me = self.client.get(self.build("/auth/me/"))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["user"]["display_name"], "Amina")
        self.assertIn("settings", me.data)

        logout = self.client.post(self.build("/auth/logout/"))
        self.assertEqual(logout.status_code, 200)
        self.assertFalse(Token.objects.filter(key=token).exists())

        after = self.client.get(self.build("/auth/me/"))
        self.assertIn(after.status_code, (401, 403))

    def test_login_rejects_bad_password(self):
        self.client.credentials()
        response = self.client.post(
            self.build("/auth/login/"),
            {"username": "amina", "password": "wrong-pass"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_anonymous_requests_are_rejected(self):
        self.client.credentials()
        response = self.client.get(self.build("/overview/"))
        self.assertIn(response.status_code, (401, 403))


# ---------------------------------------------------------------------------
# Ownership isolation
# ---------------------------------------------------------------------------


class OwnershipTests(ApiTestCase):
    def test_courses_are_scoped_to_the_signed_in_user(self):
        mine = self.client.post(
            self.build("/academics/courses/"),
            {"code": "EE321", "name": "Signals"},
            format="json",
        )
        self.assertEqual(mine.status_code, 201, mine.data)

        self.authenticate(self.other_token)
        self.client.post(
            self.build("/academics/courses/"),
            {"code": "ME210", "name": "Statics"},
            format="json",
        )
        listing = self.client.get(self.build("/academics/courses/"))
        self.assertEqual(listing.status_code, 200)
        codes = [row["code"] for row in listing.data]
        self.assertEqual(codes, ["ME210"])

        # The original owner cannot be reached even by direct id.
        self.authenticate(self.token)
        detail = self.client.get(self.build(f"/academics/courses/{mine.data['id']}/"))
        self.assertEqual(detail.status_code, 200)
        self.authenticate(self.other_token)
        blocked = self.client.get(self.build(f"/academics/courses/{mine.data['id']}/"))
        self.assertEqual(blocked.status_code, 404)

    def test_cannot_attach_another_users_course_to_a_session(self):
        mine = self.client.post(
            self.build("/academics/courses/"),
            {"code": "EE321"},
            format="json",
        )
        self.assertEqual(mine.status_code, 201, mine.data)

        self.authenticate(self.other_token)
        response = self.client.post(
            self.build("/academics/study-sessions/"),
            {
                "courses": [mine.data["id"]],
                "topics": "Revision",
                "date": timezone.localdate().isoformat(),
                "start_time": "09:00",
                "end_time": "10:00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)


# ---------------------------------------------------------------------------
# Academics
# ---------------------------------------------------------------------------


class AcademicsTests(ApiTestCase):
    def make_course(self, code="EE321", name="Signals"):
        response = self.client.post(
            self.build("/academics/courses/"),
            {"code": code, "name": name},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def test_course_code_is_normalised_and_unique(self):
        course = self.make_course(code="ee321")
        self.assertEqual(course["code"], "EE321")
        self.assertTrue(course["colour"])

        duplicate = self.client.post(
            self.build("/academics/courses/"),
            {"code": " ee321 "},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 400)

    def test_timetable_validation(self):
        course = self.make_course()
        valid = self.client.post(
            self.build("/academics/timetable/"),
            {
                "course": course["id"],
                "day": 1,
                "start_time": "08:00",
                "end_time": "10:00",
                "venue": "LH 2",
                "kind": "lecture",
            },
            format="json",
        )
        self.assertEqual(valid.status_code, 201, valid.data)
        self.assertEqual(valid.data["duration_minutes"], 120)
        self.assertEqual(valid.data["day_label"], "Tuesday")

        backwards = self.client.post(
            self.build("/academics/timetable/"),
            {
                "course": course["id"],
                "day": 1,
                "start_time": "10:00",
                "end_time": "09:00",
            },
            format="json",
        )
        self.assertEqual(backwards.status_code, 400)

    def test_study_session_lifecycle_preserves_completion(self):
        course = self.make_course()
        response = self.client.post(
            self.build("/academics/study-sessions/"),
            {
                "courses": [course["id"]],
                "topics": "Problem set 3",
                "date": timezone.localdate().isoformat(),
                "start_time": "18:00",
                "end_time": "20:00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        session_id = response.data["id"]
        self.assertEqual(response.data["status"], "planned")
        self.assertIsNone(response.data["completed_at"])

        completed = self.client.post(
            self.build(f"/academics/study-sessions/{session_id}/complete/")
        )
        self.assertEqual(completed.status_code, 200)
        self.assertEqual(completed.data["status"], "completed")
        self.assertIsNotNone(completed.data["completed_at"])

        missed = self.client.post(
            self.build(f"/academics/study-sessions/{session_id}/miss/")
        )
        self.assertEqual(missed.data["status"], "missed")
        self.assertIsNone(missed.data["completed_at"])

        reopened = self.client.post(
            self.build(f"/academics/study-sessions/{session_id}/reopen/")
        )
        self.assertEqual(reopened.data["status"], "planned")

    def test_study_session_requires_topics(self):
        response = self.client.post(
            self.build("/academics/study-sessions/"),
            {
                "topics": "   ",
                "date": timezone.localdate().isoformat(),
                "start_time": "18:00",
                "end_time": "20:00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_material_requires_google_drive_link(self):
        good = self.client.post(
            self.build("/academics/materials/"),
            {
                "semester": "Semester 1 2026",
                "drive_url": "https://drive.google.com/drive/folders/abc123",
            },
            format="json",
        )
        self.assertEqual(good.status_code, 201, good.data)

        bad = self.client.post(
            self.build("/academics/materials/"),
            {"semester": "Semester 2", "drive_url": "https://example.com/folder"},
            format="json",
        )
        self.assertEqual(bad.status_code, 400)
        self.assertIn("drive_url", bad.data)


# ---------------------------------------------------------------------------
# Workout track
# ---------------------------------------------------------------------------


class WorkoutTests(ApiTestCase):
    def test_day_creation_is_idempotent(self):
        today = timezone.localdate().isoformat()
        first = self.client.post(
            self.build("/workouts/"),
            {"date": today, "status": "completed", "notes": "Morning run"},
            format="json",
        )
        self.assertEqual(first.status_code, 201, first.data)

        second = self.client.post(
            self.build("/workouts/"),
            {"date": today, "status": "missed"},
            format="json",
        )
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(second.data["id"], first.data["id"])
        self.assertEqual(second.data["status"], "missed")
        self.assertEqual(WorkoutDay.objects.filter(user=self.user).count(), 1)

    def test_activity_marks_day_completed_and_can_be_restored(self):
        today = timezone.localdate().isoformat()
        day = self.client.post(
            self.build("/workouts/"),
            {"date": today, "status": "rest"},
            format="json",
        ).data

        activity = self.client.post(
            self.build("/workouts/activities/"),
            {"day": day["id"], "kind": "running", "duration_minutes": 40},
            format="json",
        )
        self.assertEqual(activity.status_code, 201, activity.data)
        self.assertEqual(activity.data["kind_label"], "Running")

        refreshed = self.client.get(self.build(f"/workouts/{day['id']}/"))
        self.assertEqual(refreshed.data["status"], "completed")
        self.assertEqual(refreshed.data["total_minutes"], 40)
        self.assertEqual(len(refreshed.data["activities"]), 1)

        restored = self.client.patch(
            self.build(f"/workouts/{day['id']}/"),
            {"status": "rest"},
            format="json",
        )
        self.assertEqual(restored.data["status"], "rest")

    def test_activity_rejects_another_users_day(self):
        other_day = WorkoutDay.objects.create(
            user=self.other, date=timezone.localdate()
        )
        response = self.client.post(
            self.build("/workouts/activities/"),
            {"day": other_day.id, "kind": "walking", "duration_minutes": 20},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_duration_is_validated(self):
        day = self.client.post(
            self.build("/workouts/"),
            {"date": timezone.localdate().isoformat()},
            format="json",
        ).data
        response = self.client.post(
            self.build("/workouts/activities/"),
            {"day": day["id"], "kind": "running", "duration_minutes": 0},
            format="json",
        )
        self.assertEqual(response.status_code, 400)


# ---------------------------------------------------------------------------
# Goals and ideas
# ---------------------------------------------------------------------------


class GoalTests(ApiTestCase):
    def create_goal(self, **overrides):
        today = timezone.localdate()
        payload = {
            "title": "Finish the signals project",
            "description": "Build and document the filter",
            "category": "academic",
            "start_date": today.isoformat(),
            "target_date": (today + timedelta(days=30)).isoformat(),
            "desired_outcome": "A working demo",
        }
        payload.update(overrides)
        return self.client.post(self.build("/goals/"), payload, format="json")

    def test_goal_creation_writes_status_event(self):
        response = self.create_goal()
        self.assertEqual(response.status_code, 201, response.data)
        goal = Goal.objects.get(pk=response.data["id"])
        self.assertEqual(goal.status, "active")
        events = list(goal.status_events.all())
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].to_status, "active")

    def test_goal_rejects_target_before_start(self):
        today = timezone.localdate()
        response = self.create_goal(
            start_date=today.isoformat(),
            target_date=(today - timedelta(days=1)).isoformat(),
        )
        self.assertEqual(response.status_code, 400)

    def test_complete_and_reopen_preserve_history(self):
        goal = self.create_goal().data
        completed = self.client.post(self.build(f"/goals/{goal['id']}/complete/"))
        self.assertEqual(completed.status_code, 200)
        self.assertEqual(completed.data["status"], "completed")
        self.assertIsNotNone(completed.data["completed_at"])

        reopened = self.client.post(self.build(f"/goals/{goal['id']}/reopen/"))
        self.assertEqual(reopened.data["status"], "active")
        self.assertIsNone(reopened.data["completed_at"])

        events = list(
            GoalStatusEvent.objects.filter(goal_id=goal["id"]).values_list(
                "from_status", "to_status"
            )
        )
        self.assertEqual(
            events,
            [("", "active"), ("active", "completed"), ("completed", "active")],
        )

    def test_idea_conversion_creates_goal_once(self):
        idea = self.client.post(
            self.build("/ideas/"),
            {
                "title": "Learn Kiswahili",
                "description": "Practise every evening",
                "category": "personal",
            },
            format="json",
        ).data

        converted = self.client.post(
            self.build(f"/ideas/{idea['id']}/convert/"),
            {"desired_outcome": "Hold a conversation"},
            format="json",
        )
        self.assertEqual(converted.status_code, 200, converted.data)
        self.assertEqual(converted.data["idea"]["status"], "converted")
        self.assertEqual(converted.data["goal"]["status"], "active")
        self.assertEqual(converted.data["goal"]["title"], "Learn Kiswahili")

        idea_row = Idea.objects.get(pk=idea["id"])
        self.assertIsNotNone(idea_row.converted_goal_id)
        self.assertTrue(Goal.objects.filter(pk=idea_row.converted_goal_id).exists())

        again = self.client.post(self.build(f"/ideas/{idea['id']}/convert/"))
        self.assertEqual(again.status_code, 400)

    def test_idea_cannot_be_marked_converted_directly(self):
        idea = self.client.post(
            self.build("/ideas/"),
            {"title": "Try a new routine"},
            format="json",
        ).data
        response = self.client.patch(
            self.build(f"/ideas/{idea['id']}/"),
            {"status": "converted"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)


# ---------------------------------------------------------------------------
# Money track
# ---------------------------------------------------------------------------


class MoneyTests(ApiTestCase):
    def make_transaction(self, kind, amount, category, description):
        return self.client.post(
            self.build("/money/transactions/"),
            {
                "kind": kind,
                "amount": amount,
                "category": category,
                "description": description,
                "date": timezone.localdate().isoformat(),
            },
            format="json",
        )

    def test_profile_patch_and_transaction_validation(self):
        profile = self.client.get(self.build("/money/profile/"))
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(Decimal(profile.data["opening_balance"]), Decimal("0.00"))

        updated = self.client.patch(
            self.build("/money/profile/"),
            {"opening_balance": "50000.00"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(Decimal(updated.data["opening_balance"]), Decimal("50000.00"))

        invalid = self.make_transaction("expense", "0", "food", "Lunch")
        self.assertEqual(invalid.status_code, 400)

        created = self.make_transaction("income", "25000.00", "allowance", "Monthly allowance")
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["kind_label"], "Income")
        self.assertEqual(created.data["category_label"], "Allowance")

    def test_summary_balance_and_category_breakdown(self):
        self.client.patch(
            self.build("/money/profile/"),
            {"opening_balance": "10000.00"},
            format="json",
        )
        self.make_transaction("income", "50000.00", "salary", "Part-time salary")
        self.make_transaction("expense", "20000.00", "food", "Groceries")
        self.make_transaction("expense", "5000.00", "transport", "Bus fare")

        summary = self.client.get(self.build("/money/summary/"))
        self.assertEqual(summary.status_code, 200, summary.data)
        self.assertEqual(summary.data["currency"], "TSh")
        self.assertEqual(summary.data["income"], 50000.0)
        self.assertEqual(summary.data["expenses"], 25000.0)
        self.assertEqual(summary.data["balance"], 35000.0)
        self.assertEqual(len(summary.data["monthly"]), 6)

        breakdown = {
            row["category"]: row for row in summary.data["category_breakdown"]
        }
        self.assertEqual(breakdown["salary"]["kind"], "income")
        self.assertEqual(breakdown["salary"]["total"], 50000.0)
        self.assertEqual(breakdown["salary"]["share"], 100.0)
        self.assertEqual(breakdown["food"]["total"], 20000.0)
        self.assertEqual(breakdown["food"]["share"], 80.0)
        self.assertEqual(breakdown["transport"]["total"], 5000.0)
        self.assertEqual(breakdown["transport"]["share"], 20.0)

    def test_filters_are_scoped_and_working(self):
        self.make_transaction("income", "5000.00", "gift", "Birthday")
        self.make_transaction("expense", "1000.00", "data", "Bundle")

        incomes = self.client.get(self.build("/money/transactions/?kind=income"))
        self.assertEqual(len(incomes.data), 1)
        self.assertEqual(incomes.data[0]["kind"], "income")

        self.authenticate(self.other_token)
        other = self.client.get(self.build("/money/summary/"))
        self.assertEqual(other.data["income"], 0.0)
        self.assertEqual(other.data["expenses"], 0.0)


# ---------------------------------------------------------------------------
# Tasks and overview
# ---------------------------------------------------------------------------


class TaskAndOverviewTests(ApiTestCase):
    def test_task_lifecycle(self):
        task = self.client.post(
            self.build("/tasks/"),
            {"title": "Submit lab report", "due_date": timezone.localdate().isoformat()},
            format="json",
        )
        self.assertEqual(task.status_code, 201, task.data)
        self.assertTrue(task.data["is_due_today"])

        done = self.client.post(self.build(f"/tasks/{task.data['id']}/complete/"))
        self.assertEqual(done.data["status"], "done")
        self.assertIsNotNone(done.data["completed_at"])

        reopened = self.client.post(self.build(f"/tasks/{task.data['id']}/reopen/"))
        self.assertEqual(reopened.data["status"], "open")
        self.assertIsNone(reopened.data["completed_at"])

    def test_overview_aggregates_only_own_data(self):
        today = timezone.localdate()
        self.client.patch(
            self.build("/money/profile/"),
            {"opening_balance": "1000.00"},
            format="json",
        )
        self.client.post(
            self.build("/money/transactions/"),
            {
                "kind": "income",
                "amount": "2000.00",
                "category": "gift",
                "description": "Gift",
                "date": today.isoformat(),
            },
            format="json",
        )
        goal = self.client.post(
            self.build("/goals/"),
            {
                "title": "Daily reading",
                "start_date": today.isoformat(),
                "target_date": (today + timedelta(days=7)).isoformat(),
            },
            format="json",
        ).data
        self.client.post(self.build(f"/goals/{goal['id']}/complete/"))

        WorkoutDay.objects.create(user=self.other, date=today, status="completed")
        Transaction.objects.create(
            user=self.other,
            kind="income",
            amount=Decimal("9999.00"),
            category="gift",
            description="Other user",
            date=today,
        )

        overview = self.client.get(self.build("/overview/"))
        self.assertEqual(overview.status_code, 200, overview.data)
        self.assertEqual(overview.data["today"], today.isoformat())
        self.assertEqual(overview.data["money"]["income"], 2000.0)
        self.assertEqual(overview.data["money"]["balance"], 3000.0)
        self.assertEqual(overview.data["goals"]["completed"], 1)
        self.assertEqual(overview.data["goals"]["total"], 1)
        self.assertEqual(overview.data["workout"]["completed_days"], 0)
        self.assertEqual(len(overview.data["graphs"]["money"]["series"]), 2)
        self.assertEqual(len(overview.data["graphs"]["academics"]["labels"]), 7)
        self.assertIsInstance(overview.data["recent"], list)


# ---------------------------------------------------------------------------
# Settings and notifications
# ---------------------------------------------------------------------------


class SettingsTests(ApiTestCase):
    def test_settings_are_created_on_demand_and_persisted(self):
        response = self.client.get(self.build("/settings/"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["theme"], "system")
        self.assertEqual(response.data["accent"], "indigo")

        updated = self.client.patch(
            self.build("/settings/"),
            {
                "theme": "dark",
                "accent": "teal",
                "workout_reminder_time": "19:30",
                "notifications_enabled": False,
            },
            format="json",
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(updated.data["theme"], "dark")
        self.assertEqual(updated.data["accent"], "teal")
        self.assertFalse(updated.data["notifications_enabled"])
        self.assertTrue(
            UserSettings.objects.filter(
                user=self.user, theme="dark", accent="teal"
            ).exists()
        )

    def test_invalid_theme_and_accent_are_rejected(self):
        bad_theme = self.client.patch(
            self.build("/settings/"), {"theme": "neon"}, format="json"
        )
        self.assertEqual(bad_theme.status_code, 400)

        bad_accent = self.client.patch(
            self.build("/settings/"), {"accent": "cyan"}, format="json"
        )
        self.assertEqual(bad_accent.status_code, 400)


class NotificationTests(ApiTestCase):
    def subscribe(self, endpoint="https://push.example.com/device-1"):
        return self.client.post(
            self.build("/notifications/subscribe/"),
            {
                "endpoint": endpoint,
                "keys": {"p256dh": "public-key", "auth": "auth-secret"},
            },
            format="json",
        )

    def test_config_reports_devices_and_public_key(self):
        response = self.client.get(self.build("/notifications/config/"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["devices"], 0)
        self.assertIn("vapid_public_key", response.data)
        self.assertIn("settings", response.data)

    def test_subscribe_validates_and_registers_device(self):
        incomplete = self.client.post(
            self.build("/notifications/subscribe/"),
            {"endpoint": "https://push.example.com/device-1"},
            format="json",
        )
        self.assertEqual(incomplete.status_code, 400)

        subscribed = self.subscribe()
        self.assertEqual(subscribed.status_code, 200, subscribed.data)
        self.assertEqual(subscribed.data["devices"], 1)
        self.assertTrue(
            PushSubscription.objects.filter(
                user=self.user, endpoint="https://push.example.com/device-1"
            ).exists()
        )

        unsubscribed = self.client.post(
            self.build("/notifications/unsubscribe/"),
            {"endpoint": "https://push.example.com/device-1"},
            format="json",
        )
        self.assertEqual(unsubscribed.status_code, 200)
        self.assertEqual(unsubscribed.data["devices"], 0)

    def test_test_notification_requires_a_device(self):
        response = self.client.post(self.build("/notifications/test/"))
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["sent"])

    @patch("hub.scheduling.send_web_push", return_value=PushResult(ok=True, status=201))
    @patch("hub.scheduling.vapid_configured", return_value=True)
    def test_test_notification_is_delivered_and_logged(self, _configured, _send):
        self.subscribe()
        response = self.client.post(self.build("/notifications/test/"))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["sent"])
        self.assertEqual(NotificationLog.objects.filter(user=self.user).count(), 1)
        self.assertEqual(NotificationLog.objects.get(user=self.user).status, "sent")

    def test_check_respects_disabled_notifications(self):
        self.client.patch(
            self.build("/settings/"),
            {"notifications_enabled": False},
            format="json",
        )
        response = self.client.post(self.build("/notifications/check/"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["checked"])
        self.assertEqual(response.data["candidates"], 0)

    @patch("hub.scheduling.send_web_push", return_value=PushResult(ok=True, status=201))
    @patch("hub.scheduling.vapid_configured", return_value=True)
    def test_check_dispatches_due_study_reminder_once(self, _configured, _send):
        self.subscribe()
        now = timezone.localtime()
        StudySession.objects.create(
            user=self.user,
            topics="Revision",
            date=now.date(),
            start_time=(now + timedelta(minutes=5)).time(),
            end_time=(now + timedelta(minutes=65)).time(),
            status="planned",
        )
        first = self.client.post(self.build("/notifications/check/"))
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data["sent"], 1)

        second = self.client.post(self.build("/notifications/check/"))
        self.assertEqual(second.data["sent"], 0)
        self.assertEqual(
            NotificationLog.objects.filter(user=self.user, category="study").count(), 1
        )

    def test_status_reports_recent_delivery(self):
        NotificationLog.objects.create(
            user=self.user,
            dedupe_key="manual:test",
            category="test",
            title="Hello",
            body="Body",
            status="sent",
        )
        response = self.client.get(self.build("/notifications/status/"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["recent_delivery_count"], 1)
        self.assertEqual(response.data["last_delivery"]["title"], "Hello")


# ---------------------------------------------------------------------------
# Model-level guards used by the UI contract
# ---------------------------------------------------------------------------


class ModelContractTests(ApiTestCase):
    def test_study_session_defaults_to_planned(self):
        session = StudySession.objects.create(
            user=self.user,
            topics="Reading",
            date=timezone.localdate(),
            start_time="10:00",
            end_time="11:00",
        )
        self.assertEqual(session.status, "planned")
        self.assertIsNone(session.completed_at)

    def test_material_url_and_semester_are_normalised(self):
        material = StudyMaterial.objects.create(
            user=self.user,
            semester="  Semester  1  ",
            drive_url="  https://drive.google.com/drive/folders/x  ",
        )
        self.assertEqual(material.semester, "Semester 1")
        self.assertEqual(
            material.drive_url, "https://drive.google.com/drive/folders/x"
        )

    def test_timetable_duration_property(self):
        from datetime import time

        from .models import Course

        course = Course.objects.create(user=self.user, code="EE321")
        entry = TimetableEntry.objects.create(
            user=self.user,
            course=course,
            day=0,
            start_time=time(8, 15),
            end_time=time(9, 45),
        )
        self.assertEqual(entry.duration_minutes, 90)

    def test_task_completion_timestamp_is_cleared_on_reopen(self):
        task = Task.objects.create(user=self.user, title="Do it", status="done")
        self.assertIsNotNone(task.completed_at)
        task.status = "open"
        task.save()
        task.refresh_from_db()
        self.assertIsNone(task.completed_at)
