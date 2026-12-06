"""Integration tests for planner views, status actions and rescheduling."""

from __future__ import annotations

from datetime import date, time, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from academics.models import Course, TimetableSession, Venue
from planner.models import StudySession

User = get_user_model()

PASSWORD = "Phase3-Demo-Pass-2026"

MONDAY = "2026-11-16"


class PlannerViewTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="student",
            password=PASSWORD,
            first_name="Aarav",
        )
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")
        cls.other_course = Course.objects.create(code="EE311", name="Circuit Theory")
        cls.venue = Venue.objects.create(name="Lab 2", building="Engineering")

    def setUp(self):
        self.client.force_login(self.user)

    def create_block(self, **overrides):
        data = {
            "course": self.course,
            "title": "Problem set 3",
            "date": date(2026, 11, 16),
            "start_time": time(18, 0),
            "end_time": time(19, 30),
        }
        data.update(overrides)
        return StudySession.objects.create(**data)

    def payload(self, **overrides):
        data = {
            "course": self.course.pk,
            "title": "Problem set 3",
            "date": MONDAY,
            "start_time": "18:00",
            "end_time": "19:30",
            "objective": "Finish questions 1–6.",
            "repeat": "none",
            "repeat_weekdays": [],
            "repeat_until": "",
        }
        data.update(overrides)
        return data


class AccessTests(PlannerViewTestCase):
    def test_planner_pages_require_login(self):
        self.client.logout()
        names = [
            reverse("planner:week"),
            reverse("planner:day", args=[MONDAY]),
            reverse("planner:session_create"),
        ]

        for url in names:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse("accounts:login")))


class WeekAndDayViewTests(PlannerViewTestCase):
    def test_week_view_renders_blocks_and_workload(self):
        self.create_block()

        response = self.client.get(reverse("planner:week"), {"week": MONDAY})

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "planner/week.html")
        self.assertContains(response, "Weekly study plan")
        self.assertContains(response, "Problem set 3")
        self.assertContains(response, "EE321")
        self.assertEqual(response.context["totals"]["planned_sessions"], 1)

    def test_week_view_handles_an_invalid_week_parameter(self):
        response = self.client.get(reverse("planner:week"), {"week": "not-a-date"})

        self.assertEqual(response.status_code, 200)

    def test_week_view_navigates_between_weeks(self):
        response = self.client.get(reverse("planner:week"), {"week": MONDAY})

        self.assertEqual(
            response.context["previous_week"],
            (date(2026, 11, 16) - timedelta(days=7)).isoformat(),
        )
        self.assertEqual(
            response.context["next_week"],
            (date(2026, 11, 16) + timedelta(days=7)).isoformat(),
        )

    def test_day_view_renders_blocks_lectures_and_events(self):
        self.create_block()
        TimetableSession.objects.create(
            course=self.other_course,
            venue=self.venue,
            day=0,
            start_time=time(8, 0),
            end_time=time(9, 0),
        )

        response = self.client.get(reverse("planner:day", args=[MONDAY]))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "planner/day.html")
        self.assertContains(response, "Problem set 3")
        self.assertContains(response, "EE311")
        self.assertEqual(len(response.context["sessions"]), 1)

    def test_day_today_redirects_to_the_dated_page(self):
        response = self.client.get(reverse("planner:day_today"))

        self.assertRedirects(
            response,
            reverse("planner:day", args=[timezone.localdate().isoformat()]),
        )

    def test_week_view_flags_a_lecture_conflict(self):
        TimetableSession.objects.create(
            course=self.other_course,
            venue=self.venue,
            day=0,
            start_time=time(18, 0),
            end_time=time(19, 0),
        )
        self.create_block(start_time=time(18, 30), end_time=time(19, 30))

        response = self.client.get(reverse("planner:week"), {"week": MONDAY})

        rows = response.context["days"][0]["sessions"]
        self.assertEqual(len(rows[0]["conflicts"]), 1)
        self.assertContains(response, "Conflict")


class CreateAndEditTests(PlannerViewTestCase):
    def test_create_redirects_to_courses_when_none_exist(self):
        Course.objects.all().delete()

        response = self.client.get(reverse("planner:session_create"))

        self.assertRedirects(response, reverse("academics:course_create"))

    def test_create_one_off_block(self):
        response = self.client.post(reverse("planner:session_create"), self.payload())

        session = StudySession.objects.get()
        self.assertRedirects(response, reverse("planner:session_detail", args=[session.pk]))
        self.assertEqual(session.recurrence_group, None)
        self.assertEqual(session.status, "planned")
        self.assertEqual(session.course, self.course)

    def test_create_weekly_plan_expands_into_separate_blocks(self):
        payload = self.payload(
            repeat="weekly",
            repeat_weekdays=["0", "2", "4"],
            repeat_until="2026-11-22",
        )

        response = self.client.post(reverse("planner:session_create"), payload)

        sessions = StudySession.objects.order_by("date")
        self.assertEqual(sessions.count(), 3)
        self.assertEqual(
            [s.date for s in sessions],
            [date(2026, 11, 16), date(2026, 11, 18), date(2026, 11, 20)],
        )
        self.assertEqual(len({s.recurrence_group for s in sessions}), 1)
        self.assertIsNotNone(sessions[0].recurrence_group)
        self.assertRedirects(
            response,
            f"{reverse('planner:week')}?week=2026-11-16",
        )

    def test_recurring_plan_rejects_a_conflicting_occurrence(self):
        TimetableSession.objects.create(
            course=self.other_course,
            venue=self.venue,
            day=2,
            start_time=time(18, 0),
            end_time=time(19, 0),
        )
        payload = self.payload(
            repeat="weekly",
            repeat_weekdays=["0", "2", "4"],
            repeat_until="2026-11-22",
        )

        response = self.client.post(reverse("planner:session_create"), payload)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "clashes with")
        self.assertFalse(StudySession.objects.exists())

    def test_create_rejects_a_lecture_overlap(self):
        TimetableSession.objects.create(
            course=self.other_course,
            venue=self.venue,
            day=0,
            start_time=time(18, 0),
            end_time=time(19, 0),
        )

        response = self.client.post(
            reverse("planner:session_create"),
            self.payload(start_time="18:30", end_time="19:30"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "clashes with")
        self.assertFalse(StudySession.objects.exists())

    def test_recurring_plan_requires_weekdays_and_an_end_date(self):
        payload = self.payload(repeat="weekly", repeat_weekdays=[], repeat_until="")

        response = self.client.post(reverse("planner:session_create"), payload)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Choose at least one day")
        self.assertFalse(StudySession.objects.exists())

    def test_edit_updates_only_the_selected_occurrence(self):
        group = "11111111-1111-1111-1111-111111111111"
        first = self.create_block(recurrence_group=group)
        second = self.create_block(
            title="Second occurrence",
            date=date(2026, 11, 18),
            recurrence_group=group,
        )

        response = self.client.post(
            reverse("planner:session_update", args=[first.pk]),
            self.payload(date="2026-11-17", title="Moved once"),
        )

        self.assertRedirects(response, reverse("planner:session_detail", args=[first.pk]))
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.title, "Moved once")
        self.assertEqual(first.date, date(2026, 11, 17))
        self.assertEqual(second.title, "Second occurrence")
        self.assertEqual(second.date, date(2026, 11, 18))

    def test_non_planned_block_cannot_be_edited(self):
        block = self.create_block(status="completed")

        response = self.client.get(reverse("planner:session_update", args=[block.pk]))

        self.assertRedirects(response, reverse("planner:session_detail", args=[block.pk]))

    def test_delete_requires_confirmation_then_removes_the_block(self):
        block = self.create_block()
        url = reverse("planner:session_delete", args=[block.pk])

        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)

        response = self.client.post(url)
        self.assertRedirects(response, f"{reverse('planner:week')}?week=2026-11-16")
        self.assertFalse(StudySession.objects.filter(pk=block.pk).exists())


class StatusActionTests(PlannerViewTestCase):
    def test_complete_sets_status_and_keeps_history(self):
        block = self.create_block()

        response = self.client.post(reverse("planner:session_complete", args=[block.pk]))

        self.assertRedirects(response, reverse("planner:session_detail", args=[block.pk]))
        block.refresh_from_db()
        self.assertEqual(block.status, "completed")

    def test_miss_sets_status(self):
        block = self.create_block()

        self.client.post(reverse("planner:session_miss", args=[block.pk]))

        block.refresh_from_db()
        self.assertEqual(block.status, "missed")
        self.assertTrue(block.can_reschedule)

    def test_cancel_sets_status(self):
        block = self.create_block()

        self.client.post(reverse("planner:session_cancel", args=[block.pk]))

        block.refresh_from_db()
        self.assertEqual(block.status, "cancelled")
        self.assertTrue(block.can_reopen)

    def test_status_actions_are_post_only(self):
        block = self.create_block()

        response = self.client.get(reverse("planner:session_complete", args=[block.pk]))

        self.assertEqual(response.status_code, 405)
        block.refresh_from_db()
        self.assertEqual(block.status, "planned")

    def test_reopen_returns_a_clear_block_to_planned(self):
        block = self.create_block(status="completed")

        self.client.post(reverse("planner:session_reopen", args=[block.pk]))

        block.refresh_from_db()
        self.assertEqual(block.status, "planned")

    def test_reopen_is_blocked_when_the_slot_is_now_busy(self):
        block = self.create_block(status="completed")
        TimetableSession.objects.create(
            course=self.other_course,
            venue=self.venue,
            day=0,
            start_time=time(18, 0),
            end_time=time(19, 0),
        )

        self.client.post(reverse("planner:session_reopen", args=[block.pk]))

        block.refresh_from_db()
        self.assertEqual(block.status, "completed")


class RescheduleTests(PlannerViewTestCase):
    def test_only_missed_blocks_can_be_rescheduled(self):
        block = self.create_block()

        response = self.client.get(reverse("planner:session_reschedule", args=[block.pk]))

        self.assertRedirects(response, reverse("planner:session_detail", args=[block.pk]))

    def test_reschedule_page_lists_suggestions(self):
        block = self.create_block(status="missed")

        response = self.client.get(reverse("planner:session_reschedule", args=[block.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "planner/reschedule.html")
        self.assertGreater(len(response.context["suggestions"]), 0)
        self.assertContains(response, "Approval required")

    def test_without_approval_nothing_moves(self):
        block = self.create_block(status="missed")

        response = self.client.post(
            reverse("planner:session_reschedule", args=[block.pk]),
            {"slot": "2026-11-17|18:00", "note": "Tried to skip approval"},
        )

        self.assertEqual(response.status_code, 200)
        block.refresh_from_db()
        self.assertEqual(block.status, "missed")
        self.assertEqual(StudySession.objects.count(), 1)

    def test_approval_creates_a_linked_replacement_and_preserves_history(self):
        block = self.create_block(status="missed")
        page = self.client.get(reverse("planner:session_reschedule", args=[block.pk]))
        future_slots = [
            item
            for item in page.context["suggestions"]
            if item["date"] > timezone.localdate()
        ]
        chosen = future_slots[0] if future_slots else page.context["suggestions"][-1]

        response = self.client.post(
            reverse("planner:session_reschedule", args=[block.pk]),
            {"slot": chosen["value"], "confirm": "on", "note": "Travel ran late."},
        )

        block.refresh_from_db()
        replacement = StudySession.objects.get(status="planned")

        self.assertRedirects(
            response,
            reverse("planner:session_detail", args=[replacement.pk]),
        )
        self.assertEqual(block.status, "rescheduled")
        self.assertEqual(replacement.rescheduled_from, block)
        self.assertEqual(replacement.course, block.course)
        self.assertEqual(replacement.title, block.title)
        self.assertEqual(replacement.date, chosen["date"])
        self.assertEqual(replacement.reschedule_note, "Travel ran late.")
        self.assertEqual(block.rescheduled_sessions.count(), 1)

    def test_rescheduled_block_cannot_be_rescheduled_again(self):
        block = self.create_block(status="rescheduled")

        response = self.client.get(reverse("planner:session_reschedule", args=[block.pk]))

        self.assertRedirects(response, reverse("planner:session_detail", args=[block.pk]))
