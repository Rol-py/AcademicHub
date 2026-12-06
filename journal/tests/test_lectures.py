"""Tests for tracking timetable lectures as journal activities."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.test import TestCase

from academics.models import Course, TimetableSession, Venue
from journal.lectures import (
    lecture_summary,
    pending_lecture_count,
    pending_lectures,
    upcoming_lectures,
)
from journal.models import Activity
from journal.services import record_status

MONDAY = date(2030, 1, 7)


class LectureTrackingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")
        cls.venue = Venue.objects.create(name="Lab 2", building="Engineering")

    def make_session(self, day=0, start=time(8, 0), end=time(9, 0)):
        return TimetableSession.objects.create(
            course=self.course,
            venue=self.venue,
            day=day,
            start_time=start,
            end_time=end,
        )

    def test_creates_one_planned_activity_per_occurrence(self):
        session = self.make_session()

        rows = upcoming_lectures(MONDAY, days=7)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["date"], MONDAY)
        self.assertEqual(rows[0]["session"], session)
        self.assertEqual(rows[0]["status"], "planned")
        self.assertTrue(rows[0]["is_open"])
        activity = Activity.objects.get()
        self.assertEqual(activity.activity_type, "lecture")
        self.assertEqual(activity.timetable_session, session)
        self.assertEqual(activity.course, self.course)
        self.assertEqual(activity.location, "Lab 2")
        self.assertEqual(activity.title, "EE321 — Electrical Machines II")

    def test_repeated_calls_reuse_the_activity_and_keep_the_outcome(self):
        self.make_session()
        first = upcoming_lectures(MONDAY, days=7)[0]["activity"]
        record_status(first, "completed")

        second = upcoming_lectures(MONDAY, days=7)[0]["activity"]

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Activity.objects.count(), 1)
        second.refresh_from_db()
        self.assertEqual(second.status, "completed")
        self.assertIsNotNone(second.completed_at)

    def test_lectures_already_finished_today_are_skipped(self):
        morning = self.make_session(day=0, start=time(8, 0), end=time(9, 0))
        afternoon = self.make_session(day=0, start=time(13, 0), end=time(14, 0))
        noon = datetime.combine(MONDAY, time(12, 0))

        with patch("journal.lectures.timezone.localtime", return_value=noon):
            rows = upcoming_lectures(MONDAY, days=1)

        self.assertEqual([row["session"] for row in rows], [afternoon])
        self.assertFalse(Activity.objects.filter(timetable_session=morning).exists())

    def test_attended_and_cancelled_lectures_are_counted_separately(self):
        self.make_session(day=0)
        self.make_session(day=1)
        rows = upcoming_lectures(MONDAY, days=2)
        record_status(rows[0]["activity"], "completed")
        record_status(rows[1]["activity"], "cancelled")

        counts = lecture_summary(MONDAY, MONDAY + timedelta(days=1))

        self.assertEqual(counts["total"], 2)
        self.assertEqual(counts["completed"], 1)
        self.assertEqual(counts["cancelled"], 1)
        self.assertEqual(counts["pending"], 0)
        self.assertEqual(counts["tracked"], 2)
        self.assertEqual(counts["attendance_percent"], 50)

    def test_pending_lectures_lists_only_open_activities(self):
        self.make_session(day=0)
        activity = upcoming_lectures(MONDAY, days=1)[0]["activity"]

        with patch("journal.lectures.timezone.localdate", return_value=MONDAY):
            self.assertEqual([item.pk for item in pending_lectures()], [activity.pk])
            self.assertEqual(pending_lecture_count(), 1)

            record_status(activity, "completed")
            self.assertEqual(pending_lectures(), [])
            self.assertEqual(pending_lecture_count(), 0)
