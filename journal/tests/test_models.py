"""Model tests for CR notes, quick captures and journal activities."""

from __future__ import annotations

from datetime import date, time, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from academics.models import Course, Lecturer
from journal.models import (
    Activity,
    ActivityStatusChange,
    CRNote,
    Capture,
)


class CRNoteModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")
        cls.lecturer = Lecturer.objects.create(name="Dr Mwangi")

    def test_defaults_and_labels(self):
        note = CRNote.objects.create(title="Lab group change")

        self.assertEqual(note.status, "open")
        self.assertEqual(note.priority, "normal")
        self.assertEqual(note.category, "academic_info")
        self.assertEqual(note.status_label, "Open")
        self.assertEqual(note.priority_label, "Normal")
        self.assertEqual(note.category_label, "Academic information")
        self.assertTrue(note.is_active)
        self.assertFalse(note.is_overdue)

    def test_title_is_trimmed(self):
        note = CRNote.objects.create(title="  Venue moved to Lab 4  ")

        self.assertEqual(note.title, "Venue moved to Lab 4")

    def test_blank_title_fails_validation(self):
        note = CRNote(title="   ")

        with self.assertRaises(ValidationError):
            note.full_clean()

    def test_follow_up_cannot_precede_record_date(self):
        note = CRNote(
            title="Assignment deadline",
            date=date(2026, 11, 20),
            follow_up_date=date(2026, 11, 19),
        )

        with self.assertRaises(ValidationError) as ctx:
            note.full_clean()

        self.assertIn("follow_up_date", ctx.exception.message_dict)

    def test_follow_up_states(self):
        today = timezone.localdate()
        note = CRNote.objects.create(
            title="Chase the lecturer",
            date=today - timedelta(days=7),
            follow_up_date=today - timedelta(days=1),
        )

        self.assertTrue(note.is_overdue)
        self.assertEqual(note.follow_up_state, "overdue")
        self.assertIn("Follow up", note.follow_up_label)

        note.follow_up_date = today
        note.save()
        self.assertTrue(note.is_due_today)
        self.assertEqual(note.follow_up_state, "today")

        note.follow_up_date = today + timedelta(days=3)
        note.save()
        self.assertTrue(note.is_due_soon)

        note.follow_up_date = today + timedelta(days=30)
        note.save()
        self.assertFalse(note.is_due_soon)
        self.assertEqual(note.follow_up_state, "scheduled")

    def test_closed_notes_are_not_overdue(self):
        note = CRNote.objects.create(
            title="Resolved issue",
            date=date(2026, 11, 1),
            follow_up_date=date(2026, 11, 2),
            status="resolved",
        )

        self.assertFalse(note.is_active)
        self.assertFalse(note.is_overdue)
        self.assertEqual(note.follow_up_state, "")

    def test_no_follow_up_label(self):
        note = CRNote.objects.create(title="Class announcement")

        self.assertEqual(note.follow_up_label, "No follow-up date")

    def test_str_includes_date(self):
        note = CRNote.objects.create(title="Exam venue", date=date(2026, 11, 15))

        self.assertIn("Exam venue", str(note))
        self.assertIn("15 Nov 2026", str(note))

    def test_course_and_lecturer_links(self):
        note = CRNote.objects.create(
            title="Consultation moved",
            course=self.course,
            lecturer=self.lecturer,
        )

        self.assertEqual(note.course, self.course)
        self.assertEqual(note.lecturer, self.lecturer)
        self.assertEqual(list(self.course.cr_notes.all()), [note])


class CaptureModelTests(TestCase):
    def test_defaults(self):
        capture = Capture.objects.create(content="Buy a new lab notebook")

        self.assertEqual(capture.status, "inbox")
        self.assertEqual(capture.category, "idea")
        self.assertTrue(capture.is_inbox)
        self.assertFalse(capture.is_archived)

    def test_content_is_trimmed_and_used_as_str(self):
        capture = Capture.objects.create(content="  Draft project idea\nsecond line  ")

        self.assertEqual(capture.content, "Draft project idea\nsecond line")
        self.assertIn("Draft project idea", str(capture))

    def test_blank_content_fails_validation(self):
        capture = Capture(content="   ")

        with self.assertRaises(ValidationError):
            capture.full_clean()

    def test_organise_sets_status_and_keeps_timestamp(self):
        capture = Capture.objects.create(content="Sort me")

        self.assertIsNone(capture.organised_at)
        capture.status = "organised"
        capture.organised_at = timezone.now()
        capture.save()

        self.assertEqual(capture.status_label, "Organised")
        self.assertIsNotNone(capture.organised_at)

    def test_str_falls_back_for_empty_content(self):
        capture = Capture(content="   ")
        # Avoid full_clean: the fallback exists for defensive display only.
        self.assertEqual(str(capture), "Untitled capture")


class ActivityModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")

    def test_defaults_and_labels(self):
        activity = Activity.objects.create(title="EE321 lecture")

        self.assertEqual(activity.status, "planned")
        self.assertEqual(activity.activity_type, "other")
        self.assertEqual(activity.status_label, "Planned")
        self.assertEqual(activity.time_label, "All day")
        self.assertTrue(activity.is_open)
        self.assertFalse(activity.is_closed)
        self.assertFalse(activity.has_reflection)

    def test_time_label(self):
        activity = Activity.objects.create(
            title="Study session",
            start_time=time(18, 0),
            end_time=time(19, 30),
        )

        self.assertEqual(activity.time_label, "18:00–19:30")

        activity.end_time = None
        activity.save(update_fields=["end_time"])
        self.assertEqual(activity.time_label, "18:00")

    def test_date_label_and_today_flag(self):
        activity = Activity.objects.create(
            title="Group discussion",
            date=timezone.localdate(),
        )

        self.assertTrue(activity.is_today)
        self.assertIn("Group discussion", str(activity))
        self.assertIn(activity.date.strftime("%d %B %Y"), activity.date_label)

    def test_end_time_requires_start(self):
        activity = Activity(title="Bad times", end_time=time(10, 0))

        with self.assertRaises(ValidationError) as ctx:
            activity.full_clean()

        self.assertIn("start_time", ctx.exception.message_dict)

    def test_end_time_must_follow_start(self):
        activity = Activity(
            title="Backwards",
            start_time=time(12, 0),
            end_time=time(11, 0),
        )

        with self.assertRaises(ValidationError) as ctx:
            activity.full_clean()

        self.assertIn("end_time", ctx.exception.message_dict)

    def test_title_is_trimmed(self):
        activity = Activity.objects.create(title="  Practical session  ")

        self.assertEqual(activity.title, "Practical session")

    def test_reflection_helpers(self):
        activity = Activity.objects.create(
            title="Reflected task",
            accomplished="Wrote the introduction.",
            learning="Learned how to structure the argument.",
        )

        self.assertTrue(activity.has_reflection)
        self.assertEqual(activity.reflection_count, 2)
        self.assertEqual(len(activity.reflection_entries), 2)
        self.assertEqual(
            activity.reflection_entries[0]["question"],
            "What did you accomplish?",
        )

    def test_whitespace_only_reflection_does_not_count(self):
        activity = Activity.objects.create(
            title="Blank reflection",
            accomplished="   ",
            learning="\n",
        )

        self.assertFalse(activity.has_reflection)
        self.assertEqual(activity.reflection_count, 0)
        self.assertEqual(activity.reflection_entries, [])

    def test_status_flags(self):
        activity = Activity.objects.create(title="Flags")

        self.assertTrue(activity.can_start)
        self.assertTrue(activity.can_complete)
        self.assertTrue(activity.can_mark_missed)
        self.assertTrue(activity.can_cancel)
        self.assertFalse(activity.can_reopen)
        self.assertTrue(activity.can_reschedule)

        activity.status = "in_progress"
        activity.save(update_fields=["status"])
        self.assertFalse(activity.can_start)
        self.assertTrue(activity.can_complete)

        activity.status = "completed"
        activity.save(update_fields=["status"])
        self.assertTrue(activity.can_reopen)
        self.assertFalse(activity.can_reschedule)
        self.assertTrue(activity.is_closed)

        activity.status = "missed"
        activity.save(update_fields=["status"])
        self.assertTrue(activity.is_historical)
        self.assertTrue(activity.can_reschedule)

        activity.status = "rescheduled"
        activity.save(update_fields=["status"])
        self.assertTrue(activity.is_historical)
        self.assertFalse(activity.can_reschedule)
        self.assertFalse(activity.can_reopen)

    def test_rescheduled_activity_cannot_be_rescheduled_again(self):
        original = Activity.objects.create(title="Original")
        Activity.objects.create(title="Replacement", rescheduled_from=original)

        self.assertFalse(original.can_reschedule)

    def test_status_change_labels(self):
        activity = Activity.objects.create(title="History")
        change = ActivityStatusChange.objects.create(
            activity=activity,
            from_status="",
            to_status="planned",
        )

        self.assertEqual(change.from_label, "Created")
        self.assertEqual(change.to_label, "Planned")
        self.assertIn("Created", str(change))
        self.assertIn("Planned", str(change))

    def test_course_relationship(self):
        activity = Activity.objects.create(title="Linked", course=self.course)

        self.assertEqual(list(self.course.journal_activities.all()), [activity])
