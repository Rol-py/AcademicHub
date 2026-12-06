"""Tests for the analytics dashboard and evening review views."""

from __future__ import annotations

from datetime import date, time

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from academics.models import Course
from analytics.models import DailyReview
from planner.models import StudySession

User = get_user_model()

PASSWORD = "Phase6-Demo-Pass-2026"

REVIEW_DAY = "2026-11-10"


class AnalyticsViewTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="student", password=PASSWORD, first_name="Aarav"
        )
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")

    def setUp(self):
        self.client.force_login(self.user)


class AccessTests(AnalyticsViewTestCase):
    def test_pages_require_login(self):
        self.client.logout()
        urls = [
            reverse("analytics:home"),
            reverse("analytics:review"),
            reverse("analytics:review_history"),
        ]

        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse("accounts:login")))


class AnalyticsHomeTests(AnalyticsViewTestCase):
    def test_home_renders_with_the_honesty_note(self):
        response = self.client.get(reverse("analytics:home"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "analytics/home.html")
        self.assertContains(response, "Study and activity summary")
        self.assertContains(response, "Time, not mastery.")

    def test_home_defaults_to_weekly_and_accepts_a_period(self):
        weekly = self.client.get(reverse("analytics:home"))
        self.assertEqual(weekly.context["active_period"], "weekly")

        daily = self.client.get(reverse("analytics:home"), {"period": "daily"})
        self.assertEqual(daily.context["active_period"], "daily")
        self.assertEqual(daily.context["summary"]["period"], "daily")

    def test_unknown_period_falls_back_to_weekly(self):
        response = self.client.get(reverse("analytics:home"), {"period": "yearly"})

        self.assertEqual(response.context["active_period"], "weekly")

    def test_home_summarises_study_blocks(self):
        StudySession.objects.create(
            course=self.course,
            title="Problem set 3",
            date=date(2026, 11, 16),
            start_time=time(18, 0),
            end_time=time(19, 30),
            status="completed",
        )

        response = self.client.get(reverse("analytics:home"), {"period": "weekly"})

        self.assertContains(response, "Study time by course")
        self.assertEqual(response.context["summary"]["study"]["completed_count"], 1)
        self.assertEqual(len(response.context["headlines"]), 3)

    def test_empty_window_shows_the_empty_state(self):
        response = self.client.get(reverse("analytics:home"), {"period": "monthly"})

        self.assertContains(response, "Nothing recorded in this window")


class EveningReviewTests(AnalyticsViewTestCase):
    def test_review_page_renders_the_prompts(self):
        response = self.client.get(reverse("analytics:review"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "analytics/review.html")
        self.assertContains(response, "How did today go?")
        self.assertContains(response, "What did you plan?")
        self.assertContains(response, "What should be prioritised tomorrow?")

    def test_review_accepts_a_date_parameter(self):
        response = self.client.get(reverse("analytics:review"), {"date": REVIEW_DAY})

        self.assertEqual(response.context["day"], date(2026, 11, 10))
        self.assertFalse(response.context["is_today"])

    def test_review_invalid_date_falls_back_to_today(self):
        response = self.client.get(reverse("analytics:review"), {"date": "not-a-date"})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["is_today"])

    def test_post_creates_a_review_for_the_chosen_day(self):
        response = self.client.post(
            f"{reverse('analytics:review')}?date={REVIEW_DAY}",
            {"planned": "Read chapter 4", "learned": "Torque basics"},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        review = DailyReview.objects.get()
        self.assertEqual(review.user, self.user)
        self.assertEqual(review.date, date(2026, 11, 10))
        self.assertEqual(review.planned, "Read chapter 4")
        self.assertContains(response, "Review for Tue 10 Nov 2026 saved.")

    def test_post_updates_an_existing_review(self):
        DailyReview.objects.create(
            user=self.user, date=date(2026, 11, 10), planned="Original"
        )

        self.client.post(
            f"{reverse('analytics:review')}?date={REVIEW_DAY}",
            {"planned": "Revised plan"},
        )

        self.assertEqual(DailyReview.objects.count(), 1)
        review = DailyReview.objects.get()
        self.assertEqual(review.planned, "Revised plan")

    def test_history_lists_saved_reviews(self):
        DailyReview.objects.create(
            user=self.user, date=date(2026, 11, 16), planned="Read chapter 4"
        )
        DailyReview.objects.create(
            user=self.user, date=date(2026, 11, 15), learned="Bode plots"
        )

        response = self.client.get(reverse("analytics:review_history"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "analytics/review_history.html")
        self.assertEqual(response.context["review_count"], 2)
        self.assertContains(response, "Read chapter 4")

    def test_history_is_scoped_to_the_signed_in_user(self):
        other = User.objects.create_user(username="other", password=PASSWORD)
        DailyReview.objects.create(user=other, date=date(2026, 11, 16), planned="Theirs")

        response = self.client.get(reverse("analytics:review_history"))

        self.assertEqual(response.context["review_count"], 0)
        self.assertNotContains(response, "Theirs")
