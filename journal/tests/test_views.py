"""Integration tests for CR notebook, quick capture and journal views."""

from __future__ import annotations

from datetime import date, time, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from academics.models import AcademicEvent, Course, Lecturer, TimetableSession, Venue
from journal.models import Activity, ActivityStatusChange, CRNote, Capture
from planner.models import StudySession

User = get_user_model()

PASSWORD = "Phase4-Demo-Pass-2026"


class JournalViewTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="student",
            password=PASSWORD,
            first_name="Aarav",
        )
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")
        cls.other_course = Course.objects.create(code="EE311", name="Circuit Theory")
        cls.lecturer = Lecturer.objects.create(name="Dr Mwangi")
        cls.venue = Venue.objects.create(name="Lab 2", building="Engineering")
        cls.lecture = TimetableSession.objects.create(
            course=cls.course,
            venue=cls.venue,
            day=0,
            start_time=time(8, 0),
            end_time=time(10, 0),
        )
        cls.study_block = StudySession.objects.create(
            course=cls.course,
            title="Problem set 3",
            date=date(2026, 11, 16),
            start_time=time(18, 0),
            end_time=time(19, 30),
        )

    def setUp(self):
        self.client.force_login(self.user)

    # Helpers ------------------------------------------------------------

    def create_note(self, **overrides):
        data = {
            "title": "Lab group change",
            "category": "schedule_change",
            "date": date(2026, 11, 16),
        }
        data.update(overrides)
        return CRNote.objects.create(**data)

    def create_capture(self, **overrides):
        data = {"content": "Remember the lab coat"}
        data.update(overrides)
        return Capture.objects.create(**data)

    def create_activity(self, **overrides):
        data = {
            "title": "EE321 lecture",
            "activity_type": "lecture",
            "date": date(2026, 11, 16),
            "start_time": time(8, 0),
            "end_time": time(10, 0),
            "course": self.course,
        }
        data.update(overrides)
        activity = Activity.objects.create(**data)
        ActivityStatusChange.objects.create(
            activity=activity,
            from_status="",
            to_status=activity.status,
            note="Activity created.",
        )
        return activity

    def note_payload(self, **overrides):
        data = {
            "title": "Venue moved to Lab 4",
            "category": "schedule_change",
            "description": "The Thursday practical moves to Lab 4.",
            "date": "2026-11-16",
            "course": self.course.pk,
            "lecturer": self.lecturer.pk,
            "priority": "high",
            "status": "open",
            "follow_up_date": "2026-11-18",
        }
        data.update(overrides)
        return data

    def activity_payload(self, **overrides):
        data = {
            "title": "Group discussion — project scope",
            "activity_type": "group_discussion",
            "course": self.course.pk,
            "date": "2026-11-17",
            "start_time": "14:00",
            "end_time": "15:00",
            "location": "Room 12",
        }
        data.update(overrides)
        return data


class AccessTests(JournalViewTestCase):
    def test_journal_pages_require_login(self):
        self.client.logout()
        note = self.create_note()
        capture = self.create_capture()
        activity = self.create_activity()
        names = [
            reverse("journal:notebook_list"),
            reverse("journal:notebook_create"),
            reverse("journal:notebook_detail", args=[note.pk]),
            reverse("journal:notebook_update", args=[note.pk]),
            reverse("journal:notebook_delete", args=[note.pk]),
            reverse("journal:capture_list"),
            reverse("journal:capture_create"),
            reverse("journal:capture_update", args=[capture.pk]),
            reverse("journal:capture_delete", args=[capture.pk]),
            reverse("journal:activity_list"),
            reverse("journal:activity_create"),
            reverse("journal:activity_detail", args=[activity.pk]),
            reverse("journal:activity_update", args=[activity.pk]),
            reverse("journal:activity_reflect", args=[activity.pk]),
            reverse("journal:activity_reschedule", args=[activity.pk]),
            reverse("journal:activity_delete", args=[activity.pk]),
        ]
        for url in names:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("accounts:login"), response["Location"])

    def test_navigation_marks_journal_sections_active(self):
        cases = [
            (reverse("journal:notebook_list"), "CR Notebook"),
            (reverse("journal:capture_list"), "Quick Capture"),
            (reverse("journal:activity_list"), "Experience Journal"),
        ]
        for url, label in cases:
            with self.subTest(label=label):
                response = self.client.get(url)
                active = [
                    item for item in response.context["nav_items"] if item["active"]
                ]
                self.assertEqual(len(active), 1)
                self.assertEqual(active[0]["label"], label)


class CRNotebookTests(JournalViewTestCase):
    def test_list_renders_empty_state(self):
        response = self.client.get(reverse("journal:notebook_list"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "journal/notebook_list.html")
        self.assertContains(response, "No CR notebook records")
        self.assertContains(response, "New CR record")

    def test_create_record(self):
        response = self.client.post(
            reverse("journal:notebook_create"),
            self.note_payload(),
            follow=True,
        )

        note = CRNote.objects.get()
        self.assertRedirects(
            response, reverse("journal:notebook_detail", args=[note.pk])
        )
        self.assertEqual(note.course, self.course)
        self.assertEqual(note.lecturer, self.lecturer)
        self.assertEqual(note.priority, "high")
        self.assertEqual(note.follow_up_date, date(2026, 11, 18))
        self.assertContains(response, "Venue moved to Lab 4")
        self.assertContains(response, "Saved CR notebook record")

    def test_create_rejects_follow_up_before_date(self):
        response = self.client.post(
            reverse("journal:notebook_create"),
            self.note_payload(follow_up_date="2026-11-15"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(CRNote.objects.count(), 0)
        self.assertContains(response, "cannot be before the date")

    def test_detail_shows_record_and_history_actions(self):
        note = self.create_note(description="Bring the printed slides.")

        response = self.client.get(reverse("journal:notebook_detail", args=[note.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bring the printed slides.")
        self.assertContains(response, "Move this record")
        self.assertContains(response, "Delete record")

    def test_update_record(self):
        note = self.create_note()

        response = self.client.post(
            reverse("journal:notebook_update", args=[note.pk]),
            self.note_payload(title="Venue moved again"),
            follow=True,
        )

        note.refresh_from_db()
        self.assertEqual(note.title, "Venue moved again")
        self.assertContains(response, "Updated")

    def test_list_filters_by_status_priority_category_and_query(self):
        urgent = self.create_note(title="Urgent fix", priority="urgent", status="open")
        self.create_note(title="Old issue", priority="low", status="resolved")
        self.create_note(title="Deadline note", category="deadline")

        response = self.client.get(
            reverse("journal:notebook_list"),
            {"status": "open", "priority": "urgent", "q": "urgent"},
        )

        self.assertContains(response, urgent.title)
        self.assertNotContains(response, "Old issue")
        self.assertNotContains(response, "Deadline note")

        response = self.client.get(
            reverse("journal:notebook_list"), {"category": "deadline"}
        )
        self.assertContains(response, "Deadline note")

    def test_status_action_changes_status_and_redirects(self):
        note = self.create_note()

        response = self.client.post(
            reverse("journal:notebook_status", args=[note.pk, "resolved"]),
            {"next": reverse("journal:notebook_list")},
        )

        note.refresh_from_db()
        self.assertEqual(note.status, "resolved")
        self.assertRedirects(response, reverse("journal:notebook_list"))

    def test_status_action_requires_post(self):
        note = self.create_note()

        response = self.client.get(
            reverse("journal:notebook_status", args=[note.pk, "resolved"])
        )

        self.assertEqual(response.status_code, 405)
        note.refresh_from_db()
        self.assertEqual(note.status, "open")

    def test_invalid_status_is_ignored(self):
        note = self.create_note()

        response = self.client.post(
            reverse("journal:notebook_status", args=[note.pk, "not-a-status"]),
            follow=True,
        )

        note.refresh_from_db()
        self.assertEqual(note.status, "open")
        self.assertContains(response, "not valid")

    def test_delete_flow(self):
        note = self.create_note()

        response = self.client.get(reverse("journal:notebook_delete", args=[note.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "journal/confirm_delete.html")
        self.assertContains(response, "Delete permanently")

        response = self.client.post(
            reverse("journal:notebook_delete", args=[note.pk]), follow=True
        )
        self.assertRedirects(response, reverse("journal:notebook_list"))
        self.assertFalse(CRNote.objects.exists())


class QuickCaptureTests(JournalViewTestCase):
    def test_list_renders_quick_form(self):
        response = self.client.get(reverse("journal:capture_list"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "journal/capture_list.html")
        self.assertContains(response, "Capture something now")
        self.assertContains(response, "No captures")

    def test_quick_capture_creates_inbox_item(self):
        response = self.client.post(
            reverse("journal:capture_quick"),
            {
                "content": "Ask about the lab report format",
                "category": "academic",
                "next": reverse("journal:capture_list"),
            },
            follow=True,
        )

        capture = Capture.objects.get()
        self.assertEqual(capture.status, "inbox")
        self.assertEqual(capture.category, "academic")
        self.assertRedirects(response, reverse("journal:capture_list"))
        self.assertContains(response, "Ask about the lab report format")

    def test_quick_capture_rejects_blank_content(self):
        response = self.client.post(
            reverse("journal:capture_quick"),
            {"content": "   ", "next": reverse("journal:capture_list")},
            follow=True,
        )

        self.assertEqual(Capture.objects.count(), 0)
        self.assertContains(response, "Write something before saving")

    def test_quick_capture_ignores_external_next(self):
        response = self.client.post(
            reverse("journal:capture_quick"),
            {"content": "Safe redirect", "next": "https://example.com/"},
        )

        self.assertEqual(Capture.objects.count(), 1)
        self.assertRedirects(response, reverse("journal:capture_list"))

    def test_create_form(self):
        response = self.client.post(
            reverse("journal:capture_create"),
            {"content": "A project concept", "category": "project"},
            follow=True,
        )

        self.assertRedirects(response, reverse("journal:capture_list"))
        self.assertTrue(Capture.objects.filter(category="project").exists())

    def test_update_capture(self):
        capture = self.create_capture()

        response = self.client.post(
            reverse("journal:capture_update", args=[capture.pk]),
            {"content": "Remember the lab coat and goggles", "category": "reminder"},
            follow=True,
        )

        capture.refresh_from_db()
        self.assertIn("goggles", capture.content)
        self.assertContains(response, "Capture updated")

    def test_status_organise_sets_timestamp(self):
        capture = self.create_capture()

        self.client.post(
            reverse("journal:capture_status", args=[capture.pk, "organised"])
        )

        capture.refresh_from_db()
        self.assertEqual(capture.status, "organised")
        self.assertIsNotNone(capture.organised_at)

    def test_status_back_to_inbox_clears_timestamp(self):
        capture = self.create_capture(
            status="organised", organised_at=timezone.now()
        )

        self.client.post(reverse("journal:capture_status", args=[capture.pk, "inbox"]))

        capture.refresh_from_db()
        self.assertEqual(capture.status, "inbox")
        self.assertIsNone(capture.organised_at)

    def test_archive_and_filter(self):
        inbox = self.create_capture(content="Still unsorted")
        archived = self.create_capture(content="Filed away", status="archived")

        self.client.post(
            reverse("journal:capture_status", args=[archived.pk, "archived"])
        )

        response = self.client.get(
            reverse("journal:capture_list"), {"status": "archived"}
        )
        self.assertContains(response, "Filed away")
        self.assertNotContains(response, "Still unsorted")

    def test_delete_capture(self):
        capture = self.create_capture()

        response = self.client.get(reverse("journal:capture_delete", args=[capture.pk]))
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            reverse("journal:capture_delete", args=[capture.pk]), follow=True
        )
        self.assertRedirects(response, reverse("journal:capture_list"))
        self.assertFalse(Capture.objects.exists())


class ActivityViewTests(JournalViewTestCase):
    def test_list_renders(self):
        response = self.client.get(reverse("journal:activity_list"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "journal/activity_list.html")
        self.assertContains(response, "No activities")
        self.assertContains(response, "Record activity")

    def test_create_activity_records_initial_status_history(self):
        response = self.client.post(
            reverse("journal:activity_create"),
            self.activity_payload(),
            follow=True,
        )

        activity = Activity.objects.get()
        self.assertRedirects(
            response, reverse("journal:activity_detail", args=[activity.pk])
        )
        self.assertEqual(activity.status, "planned")
        self.assertEqual(activity.status_changes.count(), 1)
        self.assertEqual(activity.status_changes.first().to_status, "planned")

    def test_create_requires_title(self):
        response = self.client.post(
            reverse("journal:activity_create"),
            self.activity_payload(title="   "),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Activity.objects.count(), 0)

    def test_prefill_from_calendar_event(self):
        event = AcademicEvent.objects.create(
            title="CAT 2",
            event_type="cat",
            date=date(2026, 11, 20),
            start_time=time(9, 0),
            end_time=time(11, 0),
            location="Main hall",
            course=self.course,
        )

        response = self.client.get(
            reverse("journal:activity_create"), {"academic_event": event.pk}
        )

        form = response.context["form"]
        self.assertEqual(form.initial["title"], "CAT 2")
        self.assertEqual(form.initial["activity_type"], "university_event")
        self.assertEqual(form.initial["date"], date(2026, 11, 20))
        self.assertEqual(form.initial["academic_event"], event.pk)
        self.assertContains(response, "Prefilled from")

    def test_prefill_from_study_block(self):
        response = self.client.get(
            reverse("journal:activity_create"),
            {"study_session": self.study_block.pk},
        )

        form = response.context["form"]
        self.assertEqual(form.initial["title"], "Problem set 3")
        self.assertEqual(form.initial["activity_type"], "study_session")
        self.assertEqual(form.initial["start_time"], time(18, 0))

    def test_prefill_from_timetable_lecture(self):
        response = self.client.get(
            reverse("journal:activity_create"),
            {"timetable_session": self.lecture.pk, "date": "2026-11-16"},
        )

        form = response.context["form"]
        self.assertEqual(form.initial["activity_type"], "lecture")
        self.assertEqual(form.initial["course"], self.course.pk)
        self.assertEqual(form.initial["date"], date(2026, 11, 16))
        self.assertEqual(form.initial["timetable_session"], self.lecture.pk)

    def test_detail_shows_prompts_and_optional_reflection_wording(self):
        activity = self.create_activity()

        response = self.client.get(
            reverse("journal:activity_detail", args=[activity.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "What did you accomplish?")
        self.assertContains(response, "No reflection yet")
        self.assertContains(response, "Status history")

    def test_update_activity(self):
        activity = self.create_activity()

        response = self.client.post(
            reverse("journal:activity_update", args=[activity.pk]),
            self.activity_payload(title="Updated discussion", location="Room 9"),
            follow=True,
        )

        activity.refresh_from_db()
        self.assertEqual(activity.title, "Updated discussion")
        self.assertEqual(activity.location, "Room 9")
        self.assertContains(response, "Updated")

    def test_rescheduled_activity_cannot_be_edited(self):
        activity = self.create_activity(status="rescheduled")

        response = self.client.get(
            reverse("journal:activity_update", args=[activity.pk]), follow=True
        )

        self.assertRedirects(
            response, reverse("journal:activity_detail", args=[activity.pk])
        )
        self.assertContains(response, "kept as history")

    def test_status_transition_planned_to_in_progress_to_completed(self):
        activity = self.create_activity()

        self.client.post(
            reverse("journal:activity_status", args=[activity.pk, "in_progress"])
        )
        activity.refresh_from_db()
        self.assertEqual(activity.status, "in_progress")

        self.client.post(
            reverse("journal:activity_status", args=[activity.pk, "completed"])
        )
        activity.refresh_from_db()
        self.assertEqual(activity.status, "completed")
        self.assertIsNotNone(activity.completed_at)
        self.assertEqual(
            list(activity.status_changes.values_list("to_status", flat=True)),
            ["planned", "in_progress", "completed"],
        )

    def test_completing_does_not_require_a_reflection(self):
        activity = self.create_activity()

        self.client.post(
            reverse("journal:activity_status", args=[activity.pk, "completed"])
        )

        activity.refresh_from_db()
        self.assertEqual(activity.status, "completed")
        self.assertFalse(activity.has_reflection)

    def test_reopen_clears_completed_timestamp(self):
        activity = self.create_activity(
            status="completed", completed_at=timezone.now()
        )

        self.client.post(
            reverse("journal:activity_status", args=[activity.pk, "planned"])
        )

        activity.refresh_from_db()
        self.assertEqual(activity.status, "planned")
        self.assertIsNone(activity.completed_at)

    def test_invalid_transition_is_rejected(self):
        activity = self.create_activity(status="completed")

        response = self.client.post(
            reverse("journal:activity_status", args=[activity.pk, "in_progress"]),
            follow=True,
        )

        activity.refresh_from_db()
        self.assertEqual(activity.status, "completed")
        self.assertContains(response, "cannot move")

    def test_direct_rescheduled_status_is_rejected(self):
        activity = self.create_activity()

        response = self.client.post(
            reverse("journal:activity_status", args=[activity.pk, "rescheduled"]),
            follow=True,
        )

        activity.refresh_from_db()
        self.assertEqual(activity.status, "planned")
        self.assertContains(response, "reschedule form")

    def test_status_action_requires_post(self):
        activity = self.create_activity()

        response = self.client.get(
            reverse("journal:activity_status", args=[activity.pk, "completed"])
        )

        self.assertEqual(response.status_code, 405)

    def test_reflection_is_saved_separately_from_status(self):
        activity = self.create_activity(status="completed")

        response = self.client.post(
            reverse("journal:activity_reflect", args=[activity.pk]),
            {
                "accomplished": "Worked through chapters 1 and 2.",
                "learning": "Load flow makes more sense now.",
                "challenges": "",
                "improvements": "Start earlier next time.",
                "additional_notes": "",
            },
            follow=True,
        )

        activity.refresh_from_db()
        self.assertEqual(activity.status, "completed")
        self.assertTrue(activity.has_reflection)
        self.assertEqual(activity.reflection_count, 3)
        self.assertIsNotNone(activity.reflection_updated_at)
        self.assertContains(response, "Reflection saved")

    def test_clearing_reflection_keeps_activity(self):
        activity = self.create_activity(
            accomplished="Something",
            reflection_updated_at=timezone.now(),
        )

        self.client.post(
            reverse("journal:activity_reflect", args=[activity.pk]),
            {
                "accomplished": "",
                "learning": "",
                "challenges": "",
                "improvements": "",
                "additional_notes": "",
            },
        )

        activity.refresh_from_db()
        self.assertFalse(activity.has_reflection)
        self.assertIsNone(activity.reflection_updated_at)
        self.assertTrue(Activity.objects.filter(pk=activity.pk).exists())

    def test_reschedule_creates_replacement_and_preserves_original(self):
        activity = self.create_activity()

        response = self.client.post(
            reverse("journal:activity_reschedule", args=[activity.pk]),
            {"new_date": "2026-11-19", "note": "Clashed with a lab."},
            follow=True,
        )

        original = Activity.objects.get(pk=activity.pk)
        replacement = Activity.objects.get(rescheduled_from=original)
        self.assertEqual(original.status, "rescheduled")
        self.assertEqual(original.date, date(2026, 11, 16))
        self.assertEqual(original.rescheduled_to, date(2026, 11, 19))
        self.assertEqual(original.reschedule_note, "Clashed with a lab.")
        self.assertEqual(replacement.status, "planned")
        self.assertEqual(replacement.date, date(2026, 11, 19))
        self.assertEqual(replacement.title, original.title)
        self.assertEqual(replacement.course, original.course)
        self.assertRedirects(
            response, reverse("journal:activity_detail", args=[replacement.pk])
        )
        self.assertContains(response, "original record is preserved")

    def test_reschedule_requires_a_new_date(self):
        activity = self.create_activity()

        response = self.client.post(
            reverse("journal:activity_reschedule", args=[activity.pk]),
            {"new_date": "2026-11-16"},
        )

        self.assertEqual(response.status_code, 200)
        activity.refresh_from_db()
        self.assertEqual(activity.status, "planned")
        self.assertContains(response, "different date")

    def test_completed_activity_cannot_be_rescheduled(self):
        activity = self.create_activity(status="completed")

        response = self.client.get(
            reverse("journal:activity_reschedule", args=[activity.pk]), follow=True
        )

        self.assertRedirects(
            response, reverse("journal:activity_detail", args=[activity.pk])
        )
        self.assertContains(response, "Only a planned or missed activity")

    def test_missed_activity_can_be_rescheduled(self):
        activity = self.create_activity(status="missed")

        response = self.client.get(
            reverse("journal:activity_reschedule", args=[activity.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "journal/activity_reschedule.html")

    def test_activity_cannot_be_rescheduled_twice(self):
        original = self.create_activity()
        Activity.objects.create(title="Replacement", rescheduled_from=original)

        response = self.client.get(
            reverse("journal:activity_reschedule", args=[original.pk]), follow=True
        )

        self.assertRedirects(
            response, reverse("journal:activity_detail", args=[original.pk])
        )

    def test_delete_activity(self):
        activity = self.create_activity()

        response = self.client.get(
            reverse("journal:activity_delete", args=[activity.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Delete permanently")

        response = self.client.post(
            reverse("journal:activity_delete", args=[activity.pk]), follow=True
        )
        self.assertRedirects(response, reverse("journal:activity_list"))
        self.assertFalse(Activity.objects.exists())
        self.assertFalse(ActivityStatusChange.objects.exists())

    def test_historical_activity_requires_extra_confirmation(self):
        activity = self.create_activity(status="missed")

        response = self.client.get(
            reverse("journal:activity_delete", args=[activity.pk])
        )
        self.assertContains(response, "confirm_history")

        response = self.client.post(
            reverse("journal:activity_delete", args=[activity.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Activity.objects.filter(pk=activity.pk).exists())
        self.assertContains(response, "history acknowledgement")

        response = self.client.post(
            reverse("journal:activity_delete", args=[activity.pk]),
            {"confirm_history": "on"},
            follow=True,
        )
        self.assertRedirects(response, reverse("journal:activity_list"))
        self.assertFalse(Activity.objects.filter(pk=activity.pk).exists())

    def test_list_filters_by_status_type_and_reflection(self):
        reflected = self.create_activity(
            title="Reflected lecture", accomplished="Took good notes."
        )
        self.create_activity(title="Plain lecture", activity_type="lecture")
        self.create_activity(
            title="Missed practical", activity_type="practical", status="missed"
        )

        response = self.client.get(
            reverse("journal:activity_list"),
            {"status": "missed", "type": "practical"},
        )
        self.assertContains(response, "Missed practical")
        self.assertNotContains(response, "Plain lecture")

        response = self.client.get(
            reverse("journal:activity_list"), {"reflection": "with"}
        )
        self.assertContains(response, "Reflected lecture")
        self.assertNotContains(response, "Plain lecture")

        response = self.client.get(
            reverse("journal:activity_list"), {"reflection": "without"}
        )
        self.assertContains(response, "Plain lecture")
        self.assertNotContains(response, "Reflected lecture")

    def test_missed_and_rescheduled_activities_appear_in_history_filters(self):
        self.create_activity(title="Missed meeting", status="missed")
        self.create_activity(title="Moved lecture", status="rescheduled")

        response = self.client.get(
            reverse("journal:activity_list"), {"status": "missed"}
        )
        self.assertContains(response, "Missed meeting")

        response = self.client.get(
            reverse("journal:activity_list"), {"status": "rescheduled"}
        )
        self.assertContains(response, "Moved lecture")
        self.assertContains(response, "stays as history")
