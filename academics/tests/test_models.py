"""Tests for the academic data model and its validation rules."""

from datetime import time

from django.core.exceptions import ValidationError
from django.test import TestCase

from academics.models import (
    AcademicEvent,
    Course,
    Lecturer,
    TimetableSession,
    Venue,
)


class CourseModelTests(TestCase):
    def test_code_is_saved_in_capitals(self):
        course = Course.objects.create(code="ee321", name="Electrical Machines II")

        course.refresh_from_db()
        self.assertEqual(course.code, "EE321")

    def test_courses_get_distinct_colours(self):
        first = Course.objects.create(code="EE321", name="Electrical Machines II")
        second = Course.objects.create(code="EE311", name="Circuit Theory")

        self.assertTrue(first.colour)
        self.assertTrue(second.colour)
        self.assertNotEqual(first.colour, second.colour)

    def test_colour_tint_contains_alpha_suffix(self):
        course = Course.objects.create(code="EE321", name="Electrical Machines II")

        self.assertEqual(course.colour_tint, f"{course.colour}26")

    def test_invalid_code_is_rejected(self):
        course = Course(code="1234", name="Invalid code")

        with self.assertRaises(ValidationError) as caught:
            course.full_clean()

        self.assertIn("code", caught.exception.message_dict)

    def test_blank_name_is_rejected(self):
        course = Course(code="EE321", name="   ")

        with self.assertRaises(ValidationError) as caught:
            course.full_clean()

        self.assertIn("name", caught.exception.message_dict)


class LecturerAndVenueTests(TestCase):
    def test_venue_label_includes_building_when_present(self):
        venue = Venue.objects.create(name="Room 204", building="Main block")

        self.assertEqual(venue.label, "Room 204, Main block")

    def test_lecturer_name_is_required(self):
        lecturer = Lecturer(name="   ")

        with self.assertRaises(ValidationError) as caught:
            lecturer.full_clean()

        self.assertIn("name", caught.exception.message_dict)


class TimetableSessionModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")
        cls.other_course = Course.objects.create(code="EE311", name="Circuit Theory")
        cls.venue = Venue.objects.create(name="Room 204")

    def make_session(self, **overrides):
        values = {
            "course": self.course,
            "venue": self.venue,
            "day": 0,
            "start_time": time(8, 0),
            "end_time": time(10, 0),
        }
        values.update(overrides)
        return TimetableSession(**values)

    def test_valid_session_passes_validation(self):
        session = self.make_session()

        session.full_clean()

    def test_duration_and_time_label(self):
        session = self.make_session()

        self.assertEqual(session.duration_minutes, 120)
        self.assertEqual(session.duration_hours, 2)
        self.assertEqual(session.time_label, "08:00–10:00")

    def test_end_time_must_be_after_start(self):
        session = self.make_session(start_time=time(10, 0), end_time=time(9, 0))

        with self.assertRaises(ValidationError) as caught:
            session.full_clean()

        self.assertIn("end_time", caught.exception.message_dict)

    def test_sessions_must_fit_inside_the_teaching_day(self):
        early = self.make_session(start_time=time(6, 0), end_time=time(8, 0))
        late = self.make_session(start_time=time(19, 0), end_time=time(21, 0))

        for session in (early, late):
            with self.subTest(start=session.start_time):
                with self.assertRaises(ValidationError) as caught:
                    session.full_clean()
                self.assertIn("start_time", caught.exception.message_dict)

    def test_weekend_day_is_rejected(self):
        session = self.make_session(day=5)

        with self.assertRaises(ValidationError) as caught:
            session.full_clean()

        self.assertIn("day", caught.exception.message_dict)

    def test_overlapping_session_is_rejected(self):
        TimetableSession.objects.create(
            course=self.course,
            venue=self.venue,
            day=0,
            start_time=time(8, 0),
            end_time=time(10, 0),
        )
        clash = self.make_session(
            course=self.other_course,
            start_time=time(9, 0),
            end_time=time(11, 0),
        )

        with self.assertRaises(ValidationError) as caught:
            clash.full_clean()

        self.assertIn("start_time", caught.exception.message_dict)

    def test_same_times_on_another_day_are_allowed(self):
        TimetableSession.objects.create(
            course=self.course,
            venue=self.venue,
            day=0,
            start_time=time(8, 0),
            end_time=time(10, 0),
        )
        session = self.make_session(day=1)

        session.full_clean()

    def test_back_to_back_sessions_are_allowed(self):
        TimetableSession.objects.create(
            course=self.course,
            venue=self.venue,
            day=0,
            start_time=time(8, 0),
            end_time=time(10, 0),
        )
        session = self.make_session(
            course=self.other_course,
            start_time=time(10, 0),
            end_time=time(12, 0),
        )

        session.full_clean()


class AcademicEventModelTests(TestCase):
    def test_all_day_event_is_allowed(self):
        event = AcademicEvent(
            title="Assignment submission",
            event_type="deadline",
            date="2026-11-20",
        )

        event.full_clean()
        self.assertEqual(event.time_label, "All day")

    def test_end_without_start_is_rejected(self):
        event = AcademicEvent(
            title="CAT",
            event_type="cat",
            date="2026-11-20",
            end_time=time(10, 0),
        )

        with self.assertRaises(ValidationError) as caught:
            event.full_clean()

        self.assertIn("start_time", caught.exception.message_dict)

    def test_end_must_be_after_start(self):
        event = AcademicEvent(
            title="CAT",
            event_type="cat",
            date="2026-11-20",
            start_time=time(10, 0),
            end_time=time(9, 0),
        )

        with self.assertRaises(ValidationError) as caught:
            event.full_clean()

        self.assertIn("end_time", caught.exception.message_dict)
