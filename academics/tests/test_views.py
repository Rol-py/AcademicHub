"""Integration tests for timetable, import, CRUD, calendar and dashboard."""

from __future__ import annotations

import io
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from academics.models import AcademicEvent, Course, Lecturer, TimetableSession, Venue
from academics.tests.helpers import uploaded
from academics.views import IMPORT_SESSION_KEY

User = get_user_model()

PASSWORD = "Phase2-Demo-Pass-2026"


class AcademicViewTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="student",
            password=PASSWORD,
            first_name="Aarav",
        )
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")
        cls.other_course = Course.objects.create(code="EE311", name="Circuit Theory")
        cls.venue = Venue.objects.create(name="Room 204")
        cls.other_venue = Venue.objects.create(name="Lab 2")

    def setUp(self):
        self.client.force_login(self.user)

    def make_session(self, **overrides):
        values = {
            "course": self.course,
            "venue": self.venue,
            "day": 0,
            "start_time": "08:00",
            "end_time": "10:00",
        }
        values.update(overrides)
        return TimetableSession.objects.create(**values)


class AccessControlTests(TestCase):
    def test_academic_pages_require_login(self):
        for name in (
            "academics:timetable",
            "academics:import_upload",
            "academics:calendar",
            "academics:course_list",
            "academics:lecturer_list",
            "academics:venue_list",
        ):
            with self.subTest(view=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse("accounts:login")))

    def test_sample_template_requires_login(self):
        response = self.client.get(reverse("academics:sample_template"))

        self.assertEqual(response.status_code, 302)


class TimetableViewTests(AcademicViewTestCase):
    def test_empty_timetable_offers_import_onboarding(self):
        response = self.client.get(reverse("academics:timetable"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "academics/timetable.html")
        self.assertContains(response, "Bring your timetable to life")
        self.assertContains(response, "course_code")

    def test_full_week_grid_renders_sessions(self):
        self.make_session()

        response = self.client.get(reverse("academics:timetable"))

        self.assertContains(response, "Weekly timetable")
        self.assertContains(response, "EE321")
        self.assertContains(response, "Monday")
        self.assertContains(response, "08:00–10:00")
        self.assertContains(response, "--height: 124px")

    def test_course_filter_limits_the_grid(self):
        self.make_session()
        self.make_session(
            course=self.other_course,
            day=2,
            start_time="14:00",
            end_time="16:00",
        )

        response = self.client.get(
            reverse("academics:timetable"), {"course": self.other_course.pk}
        )

        self.assertContains(response, "EE311")
        blocks = [block for day in response.context["days"] for block in day["blocks"]]
        self.assertEqual([block["session"].course.code for block in blocks], ["EE311"])
        self.assertContains(response, "1 session")

    def test_sample_workbook_download(self):
        response = self.client.get(reverse("academics:sample_template"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertIn("attachment", response["Content-Disposition"])
        workbook = load_workbook(io.BytesIO(response.content))
        self.assertEqual(workbook.active["A1"].value, "course_code")
        workbook.close()


class ImportFlowTests(AcademicViewTestCase):
    def upload(self, rows, headers=("course_code", "day", "venue", "time")):
        return self.client.post(
            reverse("academics:import_upload"),
            {"workbook": uploaded(rows, headers=headers)},
        )

    def test_upload_requires_a_file(self):
        response = self.client.post(reverse("academics:import_upload"), {}, follow=True)

        self.assertContains(response, "Choose an .xlsx workbook to import")

    def test_upload_redirects_to_preview_without_saving(self):
        response = self.upload([("EE321", "Monday", "Room 204", "08:00-10:00")])

        self.assertRedirects(response, reverse("academics:import_preview"))
        self.assertIn(IMPORT_SESSION_KEY, self.client.session)
        self.assertEqual(TimetableSession.objects.count(), 0)

    def test_preview_lists_rows_and_warnings(self):
        self.upload([("EE321", "Monday", "Room 204", "08:00-10:00")])

        response = self.client.get(reverse("academics:import_preview"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Review before you save")
        self.assertContains(response, "EE321")
        self.assertContains(response, "Monday")
        self.assertContains(response, "Nothing has been written")

    def test_confirm_merge_creates_the_timetable(self):
        self.upload(
            [
                ("EE321", "Monday", "Room 204", "08:00-10:00"),
                ("EE311", "Wednesday", "Lab 2", "14:00-16:00"),
            ]
        )

        response = self.client.post(
            reverse("academics:import_preview"),
            {"mode": "merge"},
            follow=True,
        )

        self.assertRedirects(response, reverse("academics:timetable"))
        self.assertContains(response, "Imported 2 sessions")
        self.assertEqual(TimetableSession.objects.count(), 2)
        self.assertTrue(Course.objects.filter(code="EE321").exists())
        self.assertTrue(Venue.objects.filter(name="Lab 2").exists())
        self.assertNotIn(IMPORT_SESSION_KEY, self.client.session)

    def test_collision_preview_is_clear_and_merge_imports_all_rows(self):
        self.upload(
            [
                ("EE321", "Monday", "Room 204", "08:00-10:00"),
                ("EE311", "Monday", "Lab 2", "09:00-11:00"),
            ]
        )

        preview = self.client.get(reverse("academics:import_preview"))

        self.assertContains(preview, "Timetable collisions — warnings only")
        self.assertContains(preview, "Row 2")
        self.assertContains(preview, "EE321")
        self.assertContains(preview, "Row 3")
        self.assertContains(preview, "EE311")
        self.assertContains(preview, "Confirm the import")

        response = self.client.post(
            reverse("academics:import_preview"),
            {"mode": "merge"},
            follow=True,
        )

        self.assertRedirects(response, reverse("academics:timetable"))
        self.assertContains(response, "Imported 2 sessions")
        self.assertEqual(TimetableSession.objects.count(), 2)
        monday_blocks = response.context["days"][0]["blocks"]
        self.assertEqual([block["lane"] for block in monday_blocks], [0, 1])
        self.assertEqual([block["lanes"] for block in monday_blocks], [2, 2])

    def test_merge_imports_a_row_that_overlaps_an_existing_session(self):
        self.make_session()
        self.upload([("EE311", "Monday", "Lab 2", "09:00-11:00")])

        preview = self.client.get(reverse("academics:import_preview"))

        self.assertContains(preview, "Timetable collisions — warnings only")
        self.assertContains(preview, "EE321")
        self.assertContains(preview, "EE311")

        response = self.client.post(
            reverse("academics:import_preview"),
            {"mode": "merge"},
            follow=True,
        )

        self.assertContains(response, "Imported 1 session")
        self.assertEqual(TimetableSession.objects.count(), 2)

    def test_confirm_requires_a_mode(self):
        self.upload([("EE321", "Monday", "Room 204", "08:00-10:00")])

        response = self.client.post(
            reverse("academics:import_preview"), {}, follow=True
        )

        self.assertContains(response, "Choose Merge or Replace")
        self.assertEqual(TimetableSession.objects.count(), 0)

    def test_replace_requires_the_confirmation_checkbox(self):
        self.make_session()
        self.upload([("EE311", "Tuesday", "Lab 2", "10:00-12:00")])

        response = self.client.post(
            reverse("academics:import_preview"),
            {"mode": "replace"},
            follow=True,
        )

        self.assertContains(response, "Tick the confirmation box")
        self.assertEqual(TimetableSession.objects.count(), 1)

    def test_replace_deletes_existing_sessions_when_confirmed(self):
        self.make_session()
        self.upload([("EE311", "Tuesday", "Lab 2", "10:00-12:00")])

        response = self.client.post(
            reverse("academics:import_preview"),
            {"mode": "replace", "confirm_replace": "on"},
            follow=True,
        )

        self.assertContains(response, "Imported 1 session")
        self.assertEqual(TimetableSession.objects.count(), 1)
        self.assertEqual(TimetableSession.objects.get().course.code, "EE311")

    def test_merge_adds_an_already_present_session(self):
        self.make_session()
        self.upload([("EE321", "Monday", "Room 204", "08:00-10:00")])

        response = self.client.post(
            reverse("academics:import_preview"),
            {"mode": "merge"},
            follow=True,
        )

        self.assertContains(response, "Imported 1 session")
        self.assertEqual(TimetableSession.objects.count(), 2)

    def test_invalid_workbook_cannot_be_confirmed(self):
        self.upload([("EE321", "Monday", "Room 204")], headers=("course_code", "day", "venue"))

        preview = self.client.get(reverse("academics:import_preview"))
        self.assertContains(preview, "Fix these problems before importing")
        self.assertContains(preview, "Missing required column: time")

        response = self.client.post(
            reverse("academics:import_preview"),
            {"mode": "merge"},
            follow=True,
        )

        self.assertContains(response, "Fix the workbook errors before importing")
        self.assertEqual(TimetableSession.objects.count(), 0)

    def test_cancel_clears_the_pending_preview(self):
        self.upload([("EE321", "Monday", "Room 204", "08:00-10:00")])

        response = self.client.post(reverse("academics:import_cancel"), follow=True)

        self.assertContains(response, "Import cancelled")
        self.assertNotIn(IMPORT_SESSION_KEY, self.client.session)

    def test_preview_requires_a_pending_upload(self):
        response = self.client.get(reverse("academics:import_preview"), follow=True)

        self.assertContains(response, "Upload a workbook to see its preview first")


class SessionCrudTests(AcademicViewTestCase):
    def test_session_form_needs_a_course_and_venue(self):
        Course.objects.all().delete()
        Venue.objects.all().delete()

        response = self.client.get(reverse("academics:session_create"), follow=True)

        self.assertRedirects(response, reverse("academics:timetable"))
        self.assertContains(response, "Add at least one course and venue")

    def test_create_session(self):
        response = self.client.post(
            reverse("academics:session_create"),
            {
                "course": self.course.pk,
                "venue": self.venue.pk,
                "day": 0,
                "start_time": "08:00",
                "end_time": "10:00",
                "notes": "",
            },
            follow=True,
        )

        self.assertRedirects(response, reverse("academics:timetable"))
        self.assertContains(response, "Added EE321 on Monday")
        self.assertEqual(TimetableSession.objects.count(), 1)

    def test_create_session_rejects_overlap(self):
        self.make_session()

        response = self.client.post(
            reverse("academics:session_create"),
            {
                "course": self.other_course.pk,
                "venue": self.other_venue.pk,
                "day": 0,
                "start_time": "09:00",
                "end_time": "11:00",
                "notes": "",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "overlaps")
        self.assertEqual(TimetableSession.objects.count(), 1)

    def test_edit_session(self):
        session = self.make_session()

        response = self.client.post(
            reverse("academics:session_update", args=[session.pk]),
            {
                "course": session.course.pk,
                "venue": session.venue.pk,
                "day": 1,
                "start_time": "10:00",
                "end_time": "12:00",
                "notes": "Moved",
            },
            follow=True,
        )

        session.refresh_from_db()
        self.assertEqual(session.day, 1)
        self.assertEqual(session.start_time.hour, 10)
        self.assertContains(response, "Updated EE321 on Tuesday")

    def test_delete_session_needs_confirmation(self):
        session = self.make_session()

        get_response = self.client.get(
            reverse("academics:session_delete", args=[session.pk])
        )
        self.assertContains(get_response, "Remove timetable session?")
        self.assertEqual(TimetableSession.objects.count(), 1)

        post_response = self.client.post(
            reverse("academics:session_delete", args=[session.pk]),
            follow=True,
        )
        self.assertEqual(TimetableSession.objects.count(), 0)
        self.assertContains(post_response, "Removed EE321")


class CourseCrudTests(AcademicViewTestCase):
    def test_course_list_shows_records(self):
        response = self.client.get(reverse("academics:course_list"))

        self.assertContains(response, "EE321")
        self.assertContains(response, "Electrical Machines II")

    def test_course_search(self):
        response = self.client.get(reverse("academics:course_list"), {"q": "Circuit"})

        self.assertContains(response, "EE311")
        self.assertNotContains(response, "EE321")

    def test_create_course(self):
        response = self.client.post(
            reverse("academics:course_create"),
            {
                "code": "EE341",
                "name": "Power Systems",
                "credits": 3,
                "lecturer": "",
                "description": "",
            },
            follow=True,
        )

        self.assertContains(response, "Added EE341")
        self.assertTrue(Course.objects.filter(code="EE341").exists())

    def test_edit_course(self):
        response = self.client.post(
            reverse("academics:course_update", args=[self.course.pk]),
            {
                "code": "EE321",
                "name": "Electrical Machines III",
                "credits": 4,
                "lecturer": "",
                "description": "",
            },
            follow=True,
        )

        self.course.refresh_from_db()
        self.assertEqual(self.course.name, "Electrical Machines III")
        self.assertContains(response, "Updated EE321")

    def test_course_with_sessions_cannot_be_deleted(self):
        self.make_session()

        response = self.client.post(
            reverse("academics:course_delete", args=[self.course.pk]), follow=True
        )

        self.assertContains(response, "still has timetable sessions")
        self.assertTrue(Course.objects.filter(pk=self.course.pk).exists())

    def test_course_without_sessions_can_be_deleted(self):
        response = self.client.post(
            reverse("academics:course_delete", args=[self.other_course.pk]), follow=True
        )

        self.assertContains(response, "Deleted EE311")
        self.assertFalse(Course.objects.filter(pk=self.other_course.pk).exists())


class LecturerAndVenueCrudTests(AcademicViewTestCase):
    def test_create_lecturer(self):
        response = self.client.post(
            reverse("academics:lecturer_create"),
            {
                "name": "Dr A. Mwangi",
                "email": "mwangi@example.com",
                "department": "Electrical Engineering",
                "phone": "",
            },
            follow=True,
        )

        self.assertContains(response, "Added Dr A. Mwangi")
        self.assertTrue(Lecturer.objects.filter(name="Dr A. Mwangi").exists())

    def test_deleting_a_lecturer_keeps_courses(self):
        lecturer = Lecturer.objects.create(name="Dr A. Mwangi")
        self.course.lecturer = lecturer
        self.course.save()

        response = self.client.post(
            reverse("academics:lecturer_delete", args=[lecturer.pk]), follow=True
        )

        self.course.refresh_from_db()
        self.assertIsNone(self.course.lecturer)
        self.assertContains(response, "Courses are now unassigned")

    def test_create_venue(self):
        response = self.client.post(
            reverse("academics:venue_create"),
            {"name": "Room 105", "building": "Main block", "capacity": 80},
            follow=True,
        )

        self.assertContains(response, "Added Room 105")
        self.assertTrue(Venue.objects.filter(name="Room 105", capacity=80).exists())

    def test_venue_in_use_cannot_be_deleted(self):
        self.make_session()

        response = self.client.post(
            reverse("academics:venue_delete", args=[self.venue.pk]), follow=True
        )

        self.assertContains(response, "used by timetable sessions")
        self.assertTrue(Venue.objects.filter(pk=self.venue.pk).exists())


class CalendarViewTests(AcademicViewTestCase):
    def test_calendar_renders_the_current_month(self):
        response = self.client.get(reverse("academics:calendar"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "academics/calendar.html")
        self.assertContains(response, timezone.localdate().strftime("%B %Y"))

    def test_calendar_shows_an_event(self):
        today = timezone.localdate()
        event = AcademicEvent.objects.create(
            title="CAT 2",
            event_type="cat",
            course=self.course,
            date=today,
        )

        response = self.client.get(reverse("academics:calendar"))

        self.assertContains(response, "CAT 2")
        self.assertContains(response, event.course.code)

    def test_calendar_type_filter(self):
        today = timezone.localdate()
        AcademicEvent.objects.create(title="CAT 2", event_type="cat", date=today)
        AcademicEvent.objects.create(title="Final exam", event_type="exam", date=today)

        response = self.client.get(reverse("academics:calendar"), {"type": "exam"})

        self.assertContains(response, "Final exam")
        self.assertNotContains(response, "CAT 2")

    def test_create_event(self):
        target = timezone.localdate() + timedelta(days=3)

        response = self.client.post(
            reverse("academics:event_create"),
            {
                "title": "Assignment 2",
                "event_type": "assignment",
                "course": self.course.pk,
                "date": target.isoformat(),
                "start_time": "",
                "end_time": "",
                "location": "",
                "notes": "",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertIn(f"month={target:%Y-%m}", response.url)
        event = AcademicEvent.objects.get(title="Assignment 2")
        self.assertEqual(event.date, target)
        self.assertEqual(event.course, self.course)

    def test_edit_event(self):
        event = AcademicEvent.objects.create(
            title="CAT 1",
            event_type="cat",
            date=timezone.localdate(),
        )

        response = self.client.post(
            reverse("academics:event_update", args=[event.pk]),
            {
                "title": "CAT 1 (moved)",
                "event_type": "cat",
                "course": "",
                "date": event.date.isoformat(),
                "start_time": "",
                "end_time": "",
                "location": "",
                "notes": "",
            },
            follow=True,
        )

        event.refresh_from_db()
        self.assertEqual(event.title, "CAT 1 (moved)")
        self.assertContains(response, "Updated CAT 1")

    def test_delete_event(self):
        event = AcademicEvent.objects.create(
            title="CAT 1",
            event_type="cat",
            date=timezone.localdate(),
        )

        response = self.client.post(
            reverse("academics:event_delete", args=[event.pk]), follow=True
        )

        self.assertFalse(AcademicEvent.objects.filter(pk=event.pk).exists())
        self.assertContains(response, "Deleted CAT 1")


class DashboardIntegrationTests(AcademicViewTestCase):
    def test_dashboard_shows_upcoming_lecture_and_deadline(self):
        today = timezone.localdate()
        next_day = (today.weekday() + 1) % 5
        self.make_session(day=next_day, start_time="08:00", end_time="10:00")
        AcademicEvent.objects.create(
            title="Project submission",
            event_type="deadline",
            course=self.course,
            date=today + timedelta(days=2),
        )

        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(response, "EE321")
        self.assertContains(response, "Room 204")
        self.assertContains(response, "Project submission")
        self.assertContains(response, "Coming events")
        self.assertContains(response, "Lectures to track")
        self.assertEqual(response.context["session_count"], 1)
        self.assertEqual(response.context["course_count"], 2)

    def test_dashboard_counts_todays_lectures_when_today_is_a_weekday(self):
        today = timezone.localdate()
        if today.weekday() > 4:
            self.skipTest("Today is a weekend; no weekday column exists.")

        self.make_session(day=today.weekday(), start_time="08:00", end_time="10:00")

        response = self.client.get(reverse("dashboard:home"))

        self.assertEqual(response.context["lectures_today"], 1)
        self.assertContains(response, "First at 08:00")

    def test_dashboard_empty_state_links_to_import(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(response, "No lectures yet")
        self.assertContains(response, reverse("academics:import_upload"))
