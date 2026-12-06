"""Tests that task deadlines become reminders.

Task reminders deliberately reuse the personal-task category and lead time, so
there is no extra preference to configure. These tests pin down when a reminder
fires, which tasks are ignored, and how tasks appear in the briefings.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from academics.models import Course
from notifications import scheduling
from notifications.models import (
    CATEGORY_EVENING_REVIEW,
    CATEGORY_MORNING_BRIEFING,
    CATEGORY_PERSONAL_TASK,
    NotificationPreference,
)
from tasks.models import Task

User = get_user_model()

EAT = ZoneInfo("Africa/Dar_es_Salaam")

MONDAY = date(2026, 11, 16)
TUESDAY = date(2026, 11, 17)


def eat(year, month, day, hour, minute=0) -> datetime:
    return timezone.make_aware(datetime(year, month, day, hour, minute), EAT)


class TaskReminderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="student", password="x")
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")

    def setUp(self):
        self.now = eat(2026, 11, 16, 7, 0)
        self.window_start = self.now - timedelta(hours=2)
        self.window_end = self.now + timedelta(hours=26)
        self.pref = NotificationPreference.for_user(self.user)
        self.tz = self.pref.tzinfo()

    def task_candidates(self, **kwargs):
        return scheduling._task_candidates(
            self.pref, self.window_start, self.window_end, self.tz
        )

    def test_a_dated_task_without_a_time_fires_at_eight(self):
        task = Task.objects.create(
            title="Hand in the report", deadline=TUESDAY, course=self.course
        )

        candidates = self.task_candidates()

        self.assertEqual(len(candidates), 1)
        candidate = candidates[0]
        self.assertEqual(candidate.fire_at, eat(2026, 11, 17, 8, 0))
        self.assertEqual(candidate.category, CATEGORY_PERSONAL_TASK)
        self.assertEqual(candidate.source_type, "task")
        self.assertEqual(candidate.source_id, task.pk)
        self.assertEqual(candidate.dedupe_key, f"task-deadline:{task.pk}")
        self.assertEqual(candidate.url, f"/tasks/{task.pk}/")
        self.assertIn("EE321", candidate.title)

    def test_a_timed_task_fires_before_its_deadline_time(self):
        Task.objects.create(
            title="Submit the form",
            deadline=MONDAY,
            deadline_time=time(10, 0),
        )

        candidates = self.task_candidates()

        self.assertEqual(len(candidates), 1)
        # 30 minutes before 10:00.
        self.assertEqual(candidates[0].fire_at, eat(2026, 11, 16, 9, 30))

    def test_the_lead_time_is_configurable(self):
        self.pref.personal_task_lead_minutes = 60
        Task.objects.create(title="Task", deadline=MONDAY, deadline_time=time(10, 0))

        candidates = self.task_candidates()

        self.assertEqual(candidates[0].fire_at, eat(2026, 11, 16, 9, 0))

    def test_completed_and_cancelled_tasks_are_ignored(self):
        Task.objects.create(title="Done", deadline=MONDAY, status="completed")
        Task.objects.create(title="Dropped", deadline=MONDAY, status="cancelled")

        self.assertEqual(self.task_candidates(), [])

    def test_tasks_without_a_deadline_are_ignored(self):
        Task.objects.create(title="Someday")

        self.assertEqual(self.task_candidates(), [])

    def test_tasks_outside_the_window_are_ignored(self):
        Task.objects.create(title="Far off", deadline=MONDAY + timedelta(days=30))

        self.assertEqual(self.task_candidates(), [])

    def test_the_personal_task_toggle_disables_task_reminders(self):
        self.pref.personal_task_reminders = False
        Task.objects.create(title="Task", deadline=MONDAY)

        self.assertEqual(self.task_candidates(), [])

    def test_collect_candidates_includes_task_reminders(self):
        Task.objects.create(title="Task", deadline=MONDAY)

        collected = scheduling.collect_candidates(
            self.pref, self.user, self.now, self.window_start, self.window_end
        )
        personal = [c for c in collected if c.category == CATEGORY_PERSONAL_TASK]

        self.assertEqual(len(personal), 1)
        self.assertEqual(personal[0].source_type, "task")


class BriefingIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="student", password="x")

    def setUp(self):
        self.pref = NotificationPreference.for_user(self.user)
        self.tz = self.pref.tzinfo()

    def test_the_morning_briefing_counts_tasks_due_that_day(self):
        Task.objects.create(title="Due today", deadline=MONDAY)
        Task.objects.create(title="Later", deadline=TUESDAY + timedelta(days=5))

        body = scheduling._briefing_body(self.user, MONDAY, self.tz)

        self.assertIn("1 task(s) due", body)

    def test_the_evening_review_counts_open_tasks(self):
        Task.objects.create(title="Open one", deadline=TUESDAY)
        Task.objects.create(title="Open two", deadline=TUESDAY)
        Task.objects.create(title="Done", status="completed")

        body = scheduling._evening_body(self.user, MONDAY)

        self.assertIn("2 open task(s)", body)
