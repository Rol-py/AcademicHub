"""Tests for the analytics aggregation services."""

from __future__ import annotations

from datetime import date, time

from django.test import TestCase

from academics.models import AcademicEvent, Course, TimetableSession, Venue
from analytics.services import (
    assignment_summary,
    build_summary,
    calendar_summary,
    cr_summary,
    day_review_data,
    headline_summaries,
    period_bounds,
    range_label,
)
from journal.models import Activity, CRNote
from planner.models import StudySession

MONDAY = date(2026, 11, 16)
TUESDAY = date(2026, 11, 17)
LAST_MONTH = date(2026, 10, 5)


class PeriodBoundsTests(TestCase):
    def test_daily_is_the_day_itself(self):
        self.assertEqual(period_bounds("daily", MONDAY), (MONDAY, MONDAY))

    def test_weekly_runs_monday_to_sunday(self):
        self.assertEqual(period_bounds("weekly", MONDAY), (MONDAY, date(2026, 11, 22)))

    def test_monthly_covers_the_calendar_month(self):
        self.assertEqual(
            period_bounds("monthly", MONDAY),
            (date(2026, 11, 1), date(2026, 11, 30)),
        )

    def test_monthly_handles_december(self):
        self.assertEqual(
            period_bounds("monthly", date(2026, 12, 15)),
            (date(2026, 12, 1), date(2026, 12, 31)),
        )

    def test_range_labels(self):
        self.assertEqual(range_label(MONDAY, MONDAY, "daily"), "Mon 16 Nov 2026")
        self.assertEqual(range_label(MONDAY, date(2026, 11, 22), "weekly"), "16 Nov – 22 Nov 2026")
        self.assertEqual(range_label(date(2026, 11, 1), date(2026, 11, 30), "monthly"), "November 2026")


class SummaryTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")
        cls.other = Course.objects.create(code="EE311", name="Circuit Theory")
        cls.venue = Venue.objects.create(name="Lab 2", building="Engineering")


class BuildSummaryTests(SummaryTestCase):
    def test_empty_window_reports_no_data(self):
        summary = build_summary("weekly", MONDAY)

        self.assertEqual(summary["period"], "weekly")
        self.assertEqual(summary["start"], MONDAY)
        self.assertFalse(summary["has_data"])
        self.assertEqual(summary["study"]["planned_sessions"], 0)
        self.assertEqual(summary["missed_total"], 0)

    def test_unknown_period_falls_back_to_weekly(self):
        summary = build_summary("fortnightly", MONDAY)

        self.assertEqual(summary["period"], "weekly")

    def test_study_totals_and_missed_are_combined(self):
        StudySession.objects.create(
            course=self.course,
            title="Problem set 3",
            date=MONDAY,
            start_time=time(18, 0),
            end_time=time(19, 30),
            status="completed",
        )
        StudySession.objects.create(
            course=self.course,
            title="Revision",
            date=TUESDAY,
            start_time=time(18, 0),
            end_time=time(19, 0),
            status="missed",
        )
        Activity.objects.create(
            title="Group work",
            activity_type="group_discussion",
            date=MONDAY,
            status="missed",
        )

        summary = build_summary("weekly", MONDAY)

        self.assertTrue(summary["has_data"])
        self.assertEqual(summary["study"]["planned_sessions"], 2)
        self.assertEqual(summary["study"]["completed_count"], 1)
        self.assertEqual(summary["study"]["missed_count"], 1)
        self.assertEqual(summary["study"]["completion_percent"], 60)
        self.assertEqual(summary["missed_total"], 2)

    def test_group_practical_and_personal_slices(self):
        Activity.objects.create(title="Group", activity_type="group_discussion", date=MONDAY)
        Activity.objects.create(title="Lab", activity_type="practical", date=MONDAY)
        Activity.objects.create(title="Errand", activity_type="personal_task", date=MONDAY)

        summary = build_summary("daily", MONDAY)

        self.assertEqual(summary["group_discussion"]["total"], 1)
        self.assertEqual(summary["practical"]["total"], 1)
        self.assertEqual(summary["personal_task"]["total"], 1)

    def test_rescheduled_activities_are_excluded(self):
        Activity.objects.create(title="Moved", date=MONDAY, status="rescheduled")

        summary = build_summary("daily", MONDAY)

        self.assertEqual(summary["activity_total"], 0)

    def test_workload_groups_by_course(self):
        StudySession.objects.create(
            course=self.course,
            title="A",
            date=MONDAY,
            start_time=time(18, 0),
            end_time=time(19, 0),
        )
        StudySession.objects.create(
            course=self.other,
            title="B",
            date=TUESDAY,
            start_time=time(18, 0),
            end_time=time(18, 30),
        )

        summary = build_summary("weekly", MONDAY)

        self.assertEqual(len(summary["workload"]), 2)
        self.assertEqual(summary["workload"][0]["course"].code, "EE321")
        self.assertEqual(summary["workload"][0]["bar_percent"], 100)


class AssignmentSummaryTests(SummaryTestCase):
    def test_completed_only_when_a_linked_activity_is_completed(self):
        upcoming = AcademicEvent.objects.create(
            title="Assignment 1", event_type="assignment", course=self.course, date=MONDAY
        )
        done = AcademicEvent.objects.create(
            title="Assignment 2", event_type="assignment", course=self.course, date=TUESDAY
        )
        Activity.objects.create(
            title="Finished it",
            date=TUESDAY,
            status="completed",
            academic_event=done,
        )
        past = AcademicEvent.objects.create(
            title="Old deadline", event_type="deadline", course=self.course, date=date(2026, 11, 10)
        )

        summary = assignment_summary(date(2026, 11, 1), date(2026, 11, 30), MONDAY)

        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["completed"], 1)
        self.assertEqual(summary["upcoming"], 1)
        self.assertEqual(summary["past"], 1)
        self.assertEqual(summary["percent"], 33)
        items = {item.pk: item for item in summary["items"]}
        self.assertTrue(items[done.pk].completed_via_journal)
        self.assertFalse(items[upcoming.pk].completed_via_journal)
        self.assertFalse(items[past.pk].completed_via_journal)

    def test_lectures_are_not_treated_as_assignments(self):
        AcademicEvent.objects.create(
            title="Lecture", event_type="lecture", course=self.course, date=MONDAY
        )

        summary = assignment_summary(MONDAY, MONDAY, MONDAY)

        self.assertEqual(summary["total"], 0)
        self.assertEqual(summary["percent"], 0)


class CalendarAndCRSummaryTests(SummaryTestCase):
    def test_calendar_groups_by_type(self):
        AcademicEvent.objects.create(title="CAT", event_type="cat", course=self.course, date=MONDAY)
        AcademicEvent.objects.create(title="CAT 2", event_type="cat", course=self.other, date=TUESDAY)
        AcademicEvent.objects.create(title="Exam", event_type="exam", course=self.course, date=TUESDAY)

        summary = calendar_summary(MONDAY, date(2026, 11, 22))

        self.assertEqual(summary["total"], 3)
        by_type = {row["event_type"]: row["total"] for row in summary["by_type"]}
        self.assertEqual(by_type["cat"], 2)
        self.assertEqual(by_type["exam"], 1)

    def test_cr_summary_counts_resolved_as_completed(self):
        CRNote.objects.create(title="Collect scripts", date=MONDAY, status="open")
        CRNote.objects.create(title="Email lecturer", date=MONDAY, status="resolved")
        CRNote.objects.create(title="Old duty", date=TUESDAY, status="archived")

        summary = cr_summary(MONDAY, date(2026, 11, 22))

        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["active"], 1)
        self.assertEqual(summary["completed"], 2)
        self.assertEqual(summary["percent"], 67)


class HeadlineSummaryTests(SummaryTestCase):
    def test_returns_one_row_per_period(self):
        StudySession.objects.create(
            course=self.course,
            title="A",
            date=MONDAY,
            start_time=time(18, 0),
            end_time=time(19, 0),
            status="completed",
        )

        rows = headline_summaries(MONDAY)

        self.assertEqual([row["period"] for row in rows], ["daily", "weekly", "monthly"])
        self.assertEqual(rows[0]["completed_hours"], 1)
        self.assertEqual(rows[1]["completed_hours"], 1)
        self.assertEqual(rows[2]["completed_hours"], 1)


class DayReviewDataTests(SummaryTestCase):
    def test_collects_lectures_blocks_activities_and_events(self):
        TimetableSession.objects.create(
            course=self.course,
            venue=self.venue,
            day=0,
            start_time=time(8, 0),
            end_time=time(9, 0),
        )
        StudySession.objects.create(
            course=self.course,
            title="Completed block",
            date=MONDAY,
            start_time=time(18, 0),
            end_time=time(19, 0),
            status="completed",
        )
        StudySession.objects.create(
            course=self.course,
            title="Missed block",
            date=MONDAY,
            start_time=time(20, 0),
            end_time=time(21, 0),
            status="missed",
        )
        Activity.objects.create(title="Finished lab", date=MONDAY, status="completed")
        AcademicEvent.objects.create(title="CAT", event_type="cat", course=self.course, date=MONDAY)

        data = day_review_data(MONDAY)

        self.assertEqual(len(data["lectures"]), 1)
        self.assertEqual(len(data["study"]), 2)
        self.assertEqual(data["planned_count"], 5)
        self.assertEqual(data["completed_count"], 2)
        self.assertEqual(data["missed_count"], 1)

    def test_empty_day(self):
        data = day_review_data(LAST_MONTH)

        self.assertEqual(data["planned_count"], 0)
        self.assertEqual(data["completed_count"], 0)
        self.assertEqual(data["missed_count"], 0)


class LectureAnalyticsTests(SummaryTestCase):
    def add_lecture_activity(self, day, status, session=None):
        return Activity.objects.create(
            title="EE321 lecture",
            activity_type="lecture",
            course=self.course,
            date=day,
            start_time=time(8, 0),
            end_time=time(9, 0),
            status=status,
            timetable_session=session,
        )

    def test_build_summary_counts_lecture_outcomes(self):
        self.add_lecture_activity(MONDAY, "completed")
        self.add_lecture_activity(TUESDAY, "planned")

        summary = build_summary("weekly", MONDAY)

        self.assertEqual(summary["lecture"]["total"], 2)
        self.assertEqual(summary["lecture"]["completed"], 1)
        self.assertEqual(summary["lecture"]["pending"], 1)
        self.assertTrue(summary["has_data"])
        weekly = next(row for row in headline_summaries(MONDAY) if row["period"] == "weekly")
        self.assertEqual(weekly["lectures_completed"], 1)
        self.assertEqual(weekly["lectures_pending"], 1)

    def test_day_review_uses_lecture_outcome_without_double_counting(self):
        session = TimetableSession.objects.create(
            course=self.course,
            venue=self.venue,
            day=0,
            start_time=time(8, 0),
            end_time=time(9, 0),
        )
        self.add_lecture_activity(MONDAY, "completed", session=session)

        data = day_review_data(MONDAY)

        self.assertEqual(len(data["lectures"]), 1)
        self.assertEqual(data["lectures"][0].tracking_status, "completed")
        self.assertEqual(len(data["activities"]), 0)
        self.assertEqual(len(data["completed_lectures"]), 1)
        self.assertEqual(data["planned_count"], 1)
        self.assertEqual(data["completed_count"], 1)
        self.assertEqual(data["missed_count"], 0)
