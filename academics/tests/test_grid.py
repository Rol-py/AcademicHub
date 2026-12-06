"""Tests for the weekly timetable geometry and overlap lanes."""

from datetime import date, time

from django.test import TestCase

from academics.grid import build_week_layout, week_dates
from academics.models import Course, TimetableSession, Venue


class WeekLayoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")
        cls.other = Course.objects.create(code="EE311", name="Circuit Theory")
        cls.venue = Venue.objects.create(name="Room 204")

    def make_session(self, course, day, start, end):
        return TimetableSession.objects.create(
            course=course,
            venue=self.venue,
            day=day,
            start_time=start,
            end_time=end,
        )

    def test_grid_has_five_days_and_hourly_slots(self):
        layout = build_week_layout([], today=date(2026, 11, 18))

        self.assertEqual([day["label"] for day in layout["days"]], [
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
        ])
        self.assertEqual(len(layout["time_slots"]), 14)
        self.assertEqual(layout["time_slots"][0]["label"], "07:00")
        self.assertEqual(layout["time_slots"][-1]["label"], "20:00")
        self.assertEqual(layout["grid_height"], "832")

    def test_multi_hour_session_is_one_continuous_block(self):
        session = self.make_session(self.course, 0, time(8, 0), time(10, 0))

        layout = build_week_layout([session], today=date(2026, 11, 16))
        block = layout["days"][0]["blocks"][0]

        self.assertEqual(block["top"], "64")
        self.assertEqual(block["height"], "124")
        self.assertEqual(block["lane"], 0)
        self.assertEqual(block["lanes"], 1)

    def test_short_session_keeps_a_readable_minimum_height(self):
        session = self.make_session(self.course, 0, time(8, 0), time(8, 30))

        layout = build_week_layout([session], today=date(2026, 11, 16))
        block = layout["days"][0]["blocks"][0]

        self.assertEqual(block["height"], "28")

    def test_overlapping_sessions_share_lanes(self):
        first = self.make_session(self.course, 0, time(8, 0), time(10, 0))
        second = self.make_session(self.other, 0, time(9, 0), time(11, 0))

        layout = build_week_layout([first, second], today=date(2026, 11, 16))
        blocks = layout["days"][0]["blocks"]

        self.assertEqual([block["lane"] for block in blocks], [0, 1])
        self.assertEqual([block["lanes"] for block in blocks], [2, 2])

    def test_subminute_overlaps_share_lanes(self):
        first = self.make_session(
            self.course, 0, time(8, 0, 30), time(9, 0, 30)
        )
        second = self.make_session(
            self.other, 0, time(9, 0), time(10, 0)
        )

        layout = build_week_layout([first, second], today=date(2026, 11, 16))
        blocks = layout["days"][0]["blocks"]

        self.assertEqual([block["lane"] for block in blocks], [0, 1])
        self.assertEqual([block["lanes"] for block in blocks], [2, 2])

    def test_sequential_sessions_use_separate_full_width_blocks(self):
        first = self.make_session(self.course, 0, time(8, 0), time(10, 0))
        second = self.make_session(self.other, 0, time(10, 0), time(12, 0))

        layout = build_week_layout([first, second], today=date(2026, 11, 16))
        blocks = layout["days"][0]["blocks"]

        self.assertEqual([block["lanes"] for block in blocks], [1, 1])

    def test_today_column_is_marked(self):
        layout = build_week_layout([], today=date(2026, 11, 18))

        self.assertTrue(layout["days"][2]["is_today"])
        self.assertFalse(layout["days"][0]["is_today"])

    def test_sessions_are_grouped_by_day(self):
        monday = self.make_session(self.course, 0, time(8, 0), time(10, 0))
        friday = self.make_session(self.other, 4, time(16, 0), time(18, 0))

        layout = build_week_layout([monday, friday], today=date(2026, 11, 16))

        self.assertEqual(len(layout["days"][0]["blocks"]), 1)
        self.assertEqual(len(layout["days"][4]["blocks"]), 1)
        self.assertEqual(len(layout["days"][2]["blocks"]), 0)
        self.assertEqual(layout["days"][4]["blocks"][0]["top"], "576")


class WeekDateTests(TestCase):
    def test_week_dates_run_monday_to_friday(self):
        dates = week_dates(date(2026, 11, 18))

        self.assertEqual(dates[0], date(2026, 11, 16))
        self.assertEqual(dates[-1], date(2026, 11, 20))
        self.assertEqual(len(dates), 5)

    def test_sunday_belongs_to_the_preceding_week(self):
        dates = week_dates(date(2026, 11, 15))

        self.assertEqual(dates[0], date(2026, 11, 9))
