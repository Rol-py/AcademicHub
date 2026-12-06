"""Tests for the derived task and project summaries."""

from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from ..models import Project, Task
from ..services import (
    attention_tasks,
    completion_metrics,
    overdue_tasks,
    project_summary,
    task_summary,
    tasks_due_between,
    upcoming_tasks,
)

User = get_user_model()


class TaskSummaryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.today = timezone.localdate()
        cls.yesterday = cls.today - timedelta(days=1)
        cls.in_three_days = cls.today + timedelta(days=3)
        cls.in_twenty_days = cls.today + timedelta(days=20)

        Task.objects.create(title="Overdue", deadline=cls.yesterday, status="in_progress")
        Task.objects.create(title="Today", deadline=cls.today, status="not_started")
        Task.objects.create(title="Soon", deadline=cls.in_three_days, status="not_started")
        Task.objects.create(title="Later", deadline=cls.in_twenty_days, status="not_started")
        Task.objects.create(title="Done", status="completed")
        Task.objects.create(title="Cancelled", status="cancelled")

    def test_counts_every_status(self):
        summary = task_summary(self.today)

        self.assertEqual(summary["total"], 6)
        self.assertEqual(summary["not_started"], 3)
        self.assertEqual(summary["in_progress"], 1)
        self.assertEqual(summary["completed"], 1)
        self.assertEqual(summary["cancelled"], 1)

    def test_open_is_not_started_plus_in_progress(self):
        self.assertEqual(task_summary(self.today)["open"], 4)

    def test_overdue_due_today_and_due_soon_only_count_open_tasks(self):
        summary = task_summary(self.today)

        self.assertEqual(summary["overdue"], 1)
        self.assertEqual(summary["due_today"], 1)
        self.assertEqual(summary["due_soon"], 1)

    def test_completed_this_week_counts_a_fresh_completion(self):
        self.assertEqual(task_summary(self.today)["completed_this_week"], 1)

    def test_percent_complete_is_rounded(self):
        self.assertEqual(task_summary(self.today)["percent_complete"], 17)

    def test_empty_database_reports_zero_without_dividing_by_zero(self):
        Task.objects.all().delete()

        self.assertEqual(task_summary(self.today)["percent_complete"], 0)


class ProjectSummaryTests(TestCase):
    def test_counts_by_status_and_archive(self):
        Project.objects.create(name="Planning", status="planning")
        Project.objects.create(name="Active", status="active")
        Project.objects.create(name="Hold", status="on_hold")
        Project.objects.create(name="Done", status="completed")
        Project.objects.create(name="Filed", status="active", is_archived=True)

        summary = project_summary()

        self.assertEqual(summary["total"], 5)
        self.assertEqual(summary["planning"], 1)
        self.assertEqual(summary["active"], 1)
        self.assertEqual(summary["on_hold"], 1)
        self.assertEqual(summary["completed"], 1)
        self.assertEqual(summary["archived"], 1)
        self.assertEqual(summary["live"], 3)


class AttentionListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.today = timezone.localdate()
        Task.objects.create(title="Overdue", deadline=cls.today - timedelta(days=2))
        Task.objects.create(title="Soonest", deadline=cls.today + timedelta(days=1))
        Task.objects.create(title="Later", deadline=cls.today + timedelta(days=5))
        Task.objects.create(title="Far away", deadline=cls.today + timedelta(days=40))
        Task.objects.create(
            title="Done", deadline=cls.today - timedelta(days=3), status="completed"
        )

    def test_attention_lists_open_tasks_inside_the_window_soonest_first(self):
        titles = [task.title for task in attention_tasks(self.today)]

        self.assertEqual(titles, ["Overdue", "Soonest", "Later"])

    def test_upcoming_excludes_overdue_tasks(self):
        titles = [task.title for task in upcoming_tasks(self.today)]

        self.assertEqual(titles, ["Soonest", "Later"])

    def test_overdue_only_lists_past_open_tasks(self):
        titles = [task.title for task in overdue_tasks(self.today)]

        self.assertEqual(titles, ["Overdue"])

    def test_attention_respects_its_limit(self):
        self.assertEqual(len(attention_tasks(self.today, limit=2)), 2)


class TasksDueBetweenTests(TestCase):
    def test_range_is_inclusive_and_open_only(self):
        start = timezone.localdate()
        end = start + timedelta(days=7)
        inside = Task.objects.create(title="Inside", deadline=start + timedelta(days=3))
        Task.objects.create(title="On start", deadline=start)
        Task.objects.create(title="On end", deadline=end)
        Task.objects.create(title="Before", deadline=start - timedelta(days=1))
        Task.objects.create(title="After", deadline=end + timedelta(days=1))
        Task.objects.create(title="Done", deadline=inside.deadline, status="completed")

        titles = {task.title for task in tasks_due_between(start, end)}

        self.assertEqual(titles, {"Inside", "On start", "On end"})


class CompletionMetricsTests(TestCase):
    def test_metrics_window(self):
        today = timezone.localdate()
        start = today - timedelta(days=6)
        end = today

        Task.objects.create(title="Done now", status="completed")
        Task.objects.create(title="Open now", deadline=today)
        Task.objects.create(title="Overdue", deadline=today - timedelta(days=2))
        Project.objects.create(name="Active", status="active")
        Project.objects.create(name="Finished", status="completed")

        metrics = completion_metrics(start, end)

        self.assertEqual(metrics["completed"], 1)
        self.assertEqual(metrics["created"], 3)
        self.assertEqual(metrics["deadline_in_window"], 2)
        self.assertEqual(metrics["open_in_window"], 2)
        self.assertEqual(metrics["overdue_open"], 1)
        self.assertEqual(metrics["projects_active"], 1)
        self.assertEqual(metrics["projects_completed"], 1)
