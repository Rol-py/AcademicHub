"""Tests for study block models, recurrence, conflicts and summaries."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time

from django.core.exceptions import ValidationError
from django.test import TestCase

from academics.models import AcademicEvent, Course, TimetableSession, Venue
from planner.conflicts import annotate_conflicts, find_free_slots, session_conflicts
from planner.models import StudySession
from planner.recurrence import build_recurrence_dates, recurrence_label
from planner.services import totals, week_bounds, workload_by_course


class PlannerTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")
        cls.other_course = Course.objects.create(code="EE311", name="Circuit Theory")
        cls.venue = Venue.objects.create(name="Lab 2", building="Engineering")

    def block(self, **overrides):
        data = {
            "course": self.course,
            "title": "Problem set 3",
            "date": date(2026, 11, 16),
            "start_time": time(18, 0),
            "end_time": time(19, 30),
        }
        data.update(overrides)
        return StudySession(**data)


class StudySessionModelTests(PlannerTestCase):
    def test_duration_and_labels(self):
        block = self.block()

        self.assertEqual(block.duration_minutes, 90)
        self.assertEqual(block.duration_hours, 1.5)
        self.assertEqual(block.time_label, "18:00–19:30")
        self.assertEqual(block.date_label, "Mon 16 Nov 2026")
        self.assertTrue(block.can_edit)
        self.assertFalse(block.is_recurring)

    def test_study_window_is_flexible_but_bounded(self):
        self.block(start_time=time(6, 0), end_time=time(7, 0)).clean()

        with self.assertRaises(ValidationError):
            self.block(start_time=time(5, 30), end_time=time(7, 0)).clean()

        with self.assertRaises(ValidationError):
            self.block(start_time=time(21, 0), end_time=time(22, 30)).clean()

    def test_end_time_must_follow_start(self):
        with self.assertRaises(ValidationError) as caught:
            self.block(start_time=time(18, 0), end_time=time(18, 0)).clean()

        self.assertIn("end_time", caught.exception.message_dict)

    def test_title_is_required_after_trimming(self):
        with self.assertRaises(ValidationError) as caught:
            self.block(title="   ").clean()

        self.assertIn("title", caught.exception.message_dict)

    def test_save_trims_the_title(self):
        block = self.block(title="  Read chapter 4  ")
        block.save()

        block.refresh_from_db()
        self.assertEqual(block.title, "Read chapter 4")

    def test_one_occurrence_per_day_per_recurrence_group(self):
        group = uuid.uuid4()
        self.block(recurrence_group=group).save()

        with self.assertRaises(Exception):
            self.block(
                title="Second block",
                start_time=time(20, 0),
                end_time=time(21, 0),
                recurrence_group=group,
            ).save()


class RecurrenceTests(PlannerTestCase):
    def test_weekly_dates_expand_on_selected_days(self):
        dates = build_recurrence_dates(
            date(2026, 11, 16),
            ["0", "2", "4"],
            date(2026, 11, 22),
        )

        self.assertEqual(
            dates,
            [date(2026, 11, 16), date(2026, 11, 18), date(2026, 11, 20)],
        )

    def test_empty_selection_or_inverted_range_returns_nothing(self):
        self.assertEqual(build_recurrence_dates(date(2026, 11, 16), [], date(2026, 11, 20)), [])
        self.assertEqual(
            build_recurrence_dates(date(2026, 11, 16), ["0"], date(2026, 11, 10)), []
        )

    def test_recurrence_label_reads_naturally(self):
        self.assertEqual(recurrence_label(["0", "2", "4"]), "Every Mon, Wed and Fri")
        self.assertEqual(recurrence_label(["1"]), "Every Tue")
        self.assertEqual(recurrence_label([]), "No repeat days")


class ConflictTests(PlannerTestCase):
    def test_lecture_conflict_is_detected(self):
        TimetableSession.objects.create(
            course=self.other_course,
            venue=self.venue,
            day=0,
            start_time=time(18, 0),
            end_time=time(19, 0),
        )
        block = self.block(start_time=time(18, 30), end_time=time(19, 30))

        items = session_conflicts(block)

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["kind"], "timetable")
        self.assertIn("EE311", items[0]["label"])

    def test_lectures_do_not_clash_at_the_weekend(self):
        TimetableSession.objects.create(
            course=self.other_course,
            venue=self.venue,
            day=0,
            start_time=time(18, 0),
            end_time=time(19, 0),
        )
        block = self.block(date=date(2026, 11, 21))  # Saturday

        self.assertEqual(session_conflicts(block), [])

    def test_calendar_event_conflict_is_detected(self):
        AcademicEvent.objects.create(
            title="CAT 2",
            event_type="cat",
            date=date(2026, 11, 16),
            start_time=time(18, 0),
            end_time=time(19, 0),
        )
        block = self.block(start_time=time(18, 30), end_time=time(19, 30))

        kinds = [item["kind"] for item in session_conflicts(block)]
        self.assertIn("event", kinds)

    def test_other_planned_study_block_conflicts(self):
        self.block(title="Flashcards", start_time=time(18, 0), end_time=time(19, 0)).save()
        block = self.block(
            title="Past papers", start_time=time(18, 30), end_time=time(19, 30)
        )

        kinds = [item["kind"] for item in session_conflicts(block)]
        self.assertEqual(kinds, ["study"])

    def test_completed_blocks_count_as_busy_but_cancelled_do_not(self):
        self.block(
            title="Completed block",
            start_time=time(18, 0),
            end_time=time(19, 0),
            status="completed",
        ).save()
        self.block(
            title="Cancelled block",
            start_time=time(18, 0),
            end_time=time(19, 0),
            status="cancelled",
        ).save()
        block = self.block(title="New block", start_time=time(18, 30), end_time=time(19, 30))

        titles = [item["title"] for item in session_conflicts(block)]
        self.assertEqual(titles, ["Completed block"])

    def test_annotate_conflicts_batches_rows(self):
        first = self.block(title="One")
        first.save()
        second = self.block(title="Two", start_time=time(20, 0), end_time=time(21, 0))
        second.save()

        rows = annotate_conflicts([first, second])

        self.assertEqual([row["session"].title for row in rows], ["One", "Two"])
        self.assertEqual(rows[0]["conflicts"], [])
        self.assertEqual(rows[1]["conflicts"], [])

    def test_free_slots_skip_the_original_time_and_busy_windows(self):
        TimetableSession.objects.create(
            course=self.other_course,
            venue=self.venue,
            day=0,
            start_time=time(18, 0),
            end_time=time(19, 0),
        )
        block = self.block(
            title="Missed block",
            start_time=time(18, 0),
            end_time=time(19, 0),
            status="missed",
        )
        block.save()

        suggestions = find_free_slots(
            block,
            days_ahead=2,
            limit=2,
            now=datetime(2026, 11, 16, 8, 0),
        )

        self.assertEqual(len(suggestions), 2)
        self.assertEqual(suggestions[0]["date"], date(2026, 11, 16))
        self.assertTrue(suggestions[0]["start_time"] < time(18, 0))
        self.assertNotEqual(suggestions[0]["start_time"], time(18, 0))
        self.assertIn("nearest free", suggestions[0]["reason"])

    def test_free_slots_respect_the_study_window(self):
        block = self.block(
            start_time=time(21, 0),
            end_time=time(22, 0),
            status="missed",
        )
        block.save()

        suggestions = find_free_slots(
            block,
            days_ahead=2,
            limit=3,
            now=datetime(2026, 11, 16, 8, 0),
        )

        for suggestion in suggestions:
            self.assertGreaterEqual(suggestion["start_time"], time(6, 0))
            self.assertLessEqual(suggestion["end_time"], time(22, 0))


class SummaryTests(PlannerTestCase):
    def test_totals_ignore_cancelled_and_rescheduled_blocks(self):
        self.block(status="completed").save()
        self.block(
            title="Planned",
            start_time=time(20, 0),
            end_time=time(21, 0),
            status="planned",
        ).save()
        self.block(
            title="Missed",
            date=date(2026, 11, 17),
            status="missed",
        ).save()
        self.block(
            title="Cancelled",
            date=date(2026, 11, 18),
            status="cancelled",
        ).save()
        self.block(
            title="Rescheduled",
            date=date(2026, 11, 19),
            status="rescheduled",
        ).save()

        summary = totals(StudySession.objects.all())

        self.assertEqual(summary["planned_sessions"], 3)
        self.assertEqual(summary["planned_minutes"], 240)
        self.assertEqual(summary["completed_minutes"], 90)
        self.assertEqual(summary["remaining_minutes"], 60)
        self.assertEqual(summary["missed_minutes"], 90)
        self.assertEqual(summary["completion_percent"], 38)

    def test_workload_groups_by_course_and_sorts(self):
        self.block().save()
        self.block(
            title="Second",
            date=date(2026, 11, 17),
            status="completed",
        ).save()
        self.block(
            course=self.other_course,
            title="Other course",
            date=date(2026, 11, 18),
            start_time=time(19, 0),
            end_time=time(19, 30),
        ).save()

        rows = workload_by_course(StudySession.objects.all())

        self.assertEqual(rows[0]["course"].code, "EE321")
        self.assertEqual(rows[0]["planned_minutes"], 180)
        self.assertEqual(rows[0]["completed_minutes"], 90)
        self.assertEqual(rows[0]["bar_percent"], 100)
        self.assertEqual(rows[1]["course"].code, "EE311")
        self.assertEqual(rows[1]["bar_percent"], 17)

    def test_week_bounds_run_monday_to_sunday(self):
        start, end = week_bounds(date(2026, 11, 18))

        self.assertEqual(start, date(2026, 11, 16))
        self.assertEqual(end, date(2026, 11, 22))
