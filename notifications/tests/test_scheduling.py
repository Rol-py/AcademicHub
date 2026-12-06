"""Tests for reminder collection, deduplication and quiet-hour deferral.

The scheduler is pure planning code, so these tests use an explicit "now" and
window and assert exactly which reminders are produced, when they fire, and
that the same reminder is never produced twice.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from academics.models import AcademicEvent, Course, TimetableSession, Venue
from journal.models import Activity, CRNote
from notifications import scheduling
from notifications.models import (
    CATEGORY_ASSIGNMENT,
    CATEGORY_CR_FOLLOWUP,
    CATEGORY_EVENING_REVIEW,
    CATEGORY_EXAM,
    CATEGORY_LECTURE,
    CATEGORY_MORNING_BRIEFING,
    CATEGORY_PERSONAL_TASK,
    CATEGORY_STUDY,
    NotificationPreference,
)
from planner.models import StudySession

User = get_user_model()

EAT = ZoneInfo("Africa/Dar_es_Salaam")

MONDAY = date(2026, 11, 16)
TUESDAY = date(2026, 11, 17)
WEDNESDAY = date(2026, 11, 18)


def eat(year, month, day, hour, minute=0) -> datetime:
    return timezone.make_aware(datetime(year, month, day, hour, minute), EAT)


class SchedulingTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="student", password="x")
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")
        cls.venue = Venue.objects.create(name="Lab 2")

        cls.lecture = TimetableSession.objects.create(
            course=cls.course,
            venue=cls.venue,
            day=0,  # Monday
            start_time=time(8, 0),
            end_time=time(10, 0),
        )
        cls.study_block = StudySession.objects.create(
            course=cls.course,
            title="Problem set 3",
            date=MONDAY,
            start_time=time(18, 0),
            end_time=time(19, 30),
            status="planned",
        )
        cls.assignment = AcademicEvent.objects.create(
            title="Lab report 2",
            event_type="assignment",
            course=cls.course,
            date=TUESDAY,
        )
        cls.exam = AcademicEvent.objects.create(
            title="CAT 1",
            event_type="exam",
            course=cls.course,
            date=WEDNESDAY,
            start_time=time(9, 0),
            end_time=time(11, 0),
        )
        cls.follow_up = CRNote.objects.create(
            title="Chase lab group change",
            category="schedule_change",
            date=MONDAY,
            follow_up_date=TUESDAY,
            status="open",
        )
        cls.task = Activity.objects.create(
            title="Print notes",
            activity_type="personal_task",
            date=MONDAY,
            start_time=time(10, 0),
            status="planned",
        )

    def setUp(self):
        self.now = eat(2026, 11, 16, 7, 0)
        self.window_start = self.now - timedelta(hours=2)
        self.window_end = self.now + timedelta(hours=26)
        self.pref = NotificationPreference.for_user(self.user)

    # Helpers ------------------------------------------------------------

    def collect(self):
        return scheduling.collect_candidates(
            self.pref, self.user, self.now, self.window_start, self.window_end
        )

    def by_category(self, category):
        return [c for c in self.collect() if c.category == category]

    # Tests --------------------------------------------------------------

    def test_window_uses_the_configured_grace_and_lookahead(self):
        start, end = scheduling.window(self.now)

        self.assertEqual(start, self.now - timedelta(hours=2))
        self.assertEqual(end, self.now + timedelta(hours=26))

    def test_lecture_reminder_fires_before_the_lecture(self):
        candidates = self.by_category(CATEGORY_LECTURE)

        self.assertEqual(len(candidates), 1)
        candidate = candidates[0]
        self.assertEqual(candidate.fire_at, eat(2026, 11, 16, 7, 45))
        self.assertEqual(candidate.source_id, self.lecture.pk)
        self.assertIn("EE321", candidate.title)
        self.assertIn("Lab 2", candidate.body)

    def test_study_reminder_fires_before_the_block(self):
        candidates = self.by_category(CATEGORY_STUDY)

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].fire_at, eat(2026, 11, 16, 17, 50))
        self.assertIn("Problem set 3", candidates[0].title)

    def test_assignment_deadline_defaults_to_end_of_day(self):
        candidates = self.by_category(CATEGORY_ASSIGNMENT)

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].fire_at, eat(2026, 11, 16, 23, 59))
        self.assertIn("Assignment", candidates[0].title)

    def test_exam_reminder_uses_the_exam_lead(self):
        candidates = self.by_category(CATEGORY_EXAM)

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].fire_at, eat(2026, 11, 16, 9, 0))
        self.assertIn("CAT 1", candidates[0].title)

    def test_cr_follow_up_uses_the_follow_up_date(self):
        candidates = self.by_category(CATEGORY_CR_FOLLOWUP)

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].fire_at, eat(2026, 11, 16, 9, 0))
        self.assertEqual(
            candidates[0].dedupe_key,
            f"cr:{self.follow_up.pk}:2026-11-17",
        )

    def test_personal_task_uses_the_task_lead(self):
        candidates = self.by_category(CATEGORY_PERSONAL_TASK)

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].fire_at, eat(2026, 11, 16, 9, 30))

    def test_morning_briefing_is_created_for_each_day_in_the_window(self):
        candidates = self.by_category(CATEGORY_MORNING_BRIEFING)

        days = sorted(c.fire_at.date() for c in candidates)
        self.assertEqual(days, [MONDAY, TUESDAY])
        self.assertEqual(
            candidates[0].dedupe_key,
            f"briefing:{self.user.pk}:2026-11-16",
        )

    def test_evening_review_only_covers_days_inside_the_window(self):
        candidates = self.by_category(CATEGORY_EVENING_REVIEW)

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].fire_at, eat(2026, 11, 16, 21, 0))

    def test_disabled_categories_produce_nothing(self):
        self.pref.lecture_reminders = False
        self.pref.study_reminders = False
        self.pref.assignment_reminders = False
        self.pref.exam_reminders = False
        self.pref.cr_followup_reminders = False
        self.pref.personal_task_reminders = False
        self.pref.morning_briefing = False
        self.pref.evening_review = False

        self.assertEqual(self.collect(), [])

    def test_quiet_hours_defer_a_reminder_instead_of_dropping_it(self):
        self.pref.quiet_hours_enabled = True
        self.pref.quiet_hours_start = time(22, 0)
        self.pref.quiet_hours_end = time(7, 0)
        self.pref.evening_review_time = time(23, 0)

        candidates = self.by_category(CATEGORY_EVENING_REVIEW)

        self.assertEqual(len(candidates), 1)
        # 23:00 on Monday is inside quiet hours, so it waits until 07:00 Tuesday.
        self.assertEqual(candidates[0].fire_at, eat(2026, 11, 17, 7, 0))
        self.assertEqual(
            candidates[0].dedupe_key,
            f"review:{self.user.pk}:2026-11-16",
        )

    def test_reminders_outside_the_window_are_ignored(self):
        # A lecture on a different weekday must not leak into this window.
        TimetableSession.objects.create(
            course=self.course,
            venue=self.venue,
            day=2,  # Wednesday, outside the 05:00–09:00 Tuesday window
            start_time=time(8, 0),
            end_time=time(10, 0),
        )

        lectures = self.by_category(CATEGORY_LECTURE)

        self.assertEqual(len(lectures), 1)
        self.assertEqual(lectures[0].fire_at, eat(2026, 11, 16, 7, 45))
