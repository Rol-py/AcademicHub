"""Tests for the Phase 6 daily-review model."""

from datetime import date

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from analytics.models import REVIEW_FIELDS, DailyReview

User = get_user_model()


class DailyReviewModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="student", password="x")

    def test_defaults_to_today(self):
        review = DailyReview.objects.create(user=self.user)

        self.assertEqual(review.date, timezone.localdate())
        self.assertFalse(review.has_content)
        self.assertEqual(review.filled_count, 0)

    def test_content_and_filled_count_track_answered_prompts(self):
        review = DailyReview.objects.create(
            user=self.user,
            planned="Read chapter 4",
            learned="  ",
            tomorrow="Revise the problem set",
        )

        self.assertTrue(review.has_content)
        self.assertEqual(review.filled_count, 2)
        self.assertEqual(
            [row["field"] for row in review.entries],
            ["planned", "tomorrow"],
        )
        self.assertEqual(review.entries[0]["label"], "Planned")
        self.assertEqual(review.entries[0]["prompt"], "What did you plan?")

    def test_one_review_per_user_per_day(self):
        DailyReview.objects.create(user=self.user, date="2026-11-16")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DailyReview.objects.create(user=self.user, date="2026-11-16")

    def test_different_users_may_review_the_same_day(self):
        other = User.objects.create_user(username="other", password="x")

        DailyReview.objects.create(user=self.user, date="2026-11-16")
        DailyReview.objects.create(user=other, date="2026-11-16")

        self.assertEqual(DailyReview.objects.filter(date="2026-11-16").count(), 2)

    def test_str_and_review_fields(self):
        review = DailyReview.objects.create(
            user=self.user, date=date(2026, 11, 16)
        )

        self.assertEqual(str(review), "Review · 16 Nov 2026")
        self.assertEqual(
            REVIEW_FIELDS,
            ("planned", "completed", "missed", "learned", "improve", "tomorrow"),
        )
