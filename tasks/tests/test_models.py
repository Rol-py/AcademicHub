"""Model tests for tasks, subtasks and projects.

The interesting behaviour lives in the derived properties (progress, overdue and
due-state) and in the validation that keeps the hierarchy sane, so those are the
focus here rather than the plain field declarations.
"""

from __future__ import annotations

from datetime import date, time, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from academics.models import Course

from ..models import Project, Task, TaskStatusChange

User = get_user_model()


class ProjectModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.project = Project.objects.create(name="Embedded systems build")

    def test_str_is_the_name(self):
        self.assertEqual(str(self.project), "Embedded systems build")

    def test_name_whitespace_is_collapsed(self):
        project = Project.objects.create(name="  Final   year  project  ")

        self.assertEqual(project.name, "Final year project")

    def test_defaults_are_planning_and_medium(self):
        self.assertEqual(self.project.status, "planning")
        self.assertEqual(self.project.priority, "medium")
        self.assertFalse(self.project.is_archived)

    def test_progress_is_zero_with_no_tasks(self):
        self.assertEqual(self.project.progress_percent, 0)
        self.assertEqual(self.project.task_count, 0)

    def test_progress_is_derived_from_completed_tasks(self):
        Task.objects.create(title="A", project=self.project, status="completed")
        Task.objects.create(title="B", project=self.project, status="in_progress")
        Task.objects.create(title="C", project=self.project, status="not_started")
        Task.objects.create(title="D", project=self.project, status="completed")

        self.assertEqual(self.project.task_count, 4)
        self.assertEqual(self.project.completed_task_count, 2)
        self.assertEqual(self.project.progress_percent, 50)

    def test_cancelled_tasks_are_excluded_from_the_progress_denominator(self):
        Task.objects.create(title="A", project=self.project, status="completed")
        Task.objects.create(title="B", project=self.project, status="cancelled")

        # One completed out of one considered task, not one out of two.
        self.assertEqual(self.project.progress_percent, 100)

    def test_outstanding_and_overdue_counts(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        Task.objects.create(
            title="Late", project=self.project, deadline=yesterday, status="in_progress"
        )
        Task.objects.create(title="Open", project=self.project, status="not_started")
        Task.objects.create(
            title="Done",
            project=self.project,
            deadline=yesterday,
            status="completed",
        )

        self.assertEqual(self.project.outstanding_task_count, 2)
        self.assertEqual(self.project.overdue_task_count, 1)

    def test_next_deadline_is_the_soonest_open_deadline(self):
        later = timezone.localdate() + timedelta(days=10)
        sooner = timezone.localdate() + timedelta(days=2)
        Task.objects.create(title="Later", project=self.project, deadline=later)
        soonest = Task.objects.create(title="Sooner", project=self.project, deadline=sooner)
        Task.objects.create(
            title="Done",
            project=self.project,
            deadline=timezone.localdate(),
            status="completed",
        )

        self.assertEqual(self.project.next_deadline, soonest)

    def test_target_before_start_is_rejected(self):
        project = Project(
            name="Bad dates",
            start_date=date(2026, 5, 10),
            target_date=date(2026, 5, 1),
        )

        with self.assertRaises(ValidationError) as ctx:
            project.full_clean()

        self.assertIn("target_date", ctx.exception.message_dict)

    def test_overdue_flag_respects_target_and_status(self):
        project = Project.objects.create(
            name="Late project",
            target_date=timezone.localdate() - timedelta(days=1),
            status="active",
        )
        self.assertTrue(project.is_overdue)

        project.status = "completed"
        project.save()
        self.assertFalse(project.is_overdue)

    def test_archiving_hides_a_project_from_the_open_state(self):
        project = Project.objects.create(name="Archived", status="active")
        project.is_archived = True
        project.save()

        self.assertFalse(project.is_open)


class TaskModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")
        cls.project = Project.objects.create(name="Project")

    def test_str_is_the_title(self):
        task = Task.objects.create(title="Draft the report")

        self.assertEqual(str(task), "Draft the report")

    def test_title_whitespace_is_collapsed(self):
        task = Task.objects.create(title="  Draft   the   report ")

        self.assertEqual(task.title, "Draft the report")

    def test_defaults(self):
        task = Task.objects.create(title="Task")

        self.assertEqual(task.status, "not_started")
        self.assertEqual(task.priority, "medium")
        self.assertIsNone(task.completed_at)

    def test_saving_as_completed_stamps_the_completion_time(self):
        task = Task.objects.create(title="Task", status="completed")

        self.assertIsNotNone(task.completed_at)

    def test_reopening_clears_the_completion_time(self):
        task = Task.objects.create(title="Task", status="completed")
        task.status = "in_progress"
        task.save()

        self.assertIsNone(task.completed_at)

    def test_deadline_before_start_is_rejected(self):
        task = Task(
            title="Bad dates",
            start_date=date(2026, 5, 10),
            deadline=date(2026, 5, 1),
        )

        with self.assertRaises(ValidationError) as ctx:
            task.full_clean()

        self.assertIn("deadline", ctx.exception.message_dict)

    def test_deadline_time_without_a_deadline_is_rejected(self):
        task = Task(title="Timed but undated", deadline_time=time(14, 0))

        with self.assertRaises(ValidationError) as ctx:
            task.full_clean()

        self.assertIn("deadline_time", ctx.exception.message_dict)

    def test_a_task_cannot_be_its_own_parent(self):
        task = Task.objects.create(title="Parent")
        task.parent = task

        with self.assertRaises(ValidationError) as ctx:
            task.full_clean()

        self.assertIn("parent", ctx.exception.message_dict)

    def test_subtasks_cannot_be_nested_more_than_one_level(self):
        parent = Task.objects.create(title="Parent")
        child = Task.objects.create(title="Child", parent=parent)
        grandchild = Task(title="Grandchild", parent=child)

        with self.assertRaises(ValidationError) as ctx:
            grandchild.full_clean()

        self.assertIn("parent", ctx.exception.message_dict)

    def test_subtask_helpers(self):
        parent = Task.objects.create(title="Parent")
        Task.objects.create(title="One", parent=parent, status="completed")
        Task.objects.create(title="Two", parent=parent)

        self.assertTrue(parent.has_subtasks)
        self.assertEqual(parent.subtask_count, 2)
        self.assertEqual(parent.completed_subtask_count, 1)
        self.assertEqual(parent.subtask_progress_percent, 50)

        child = parent.subtasks.first()
        self.assertTrue(child.is_subtask)

    def test_due_state_transitions(self):
        today = timezone.localdate()
        overdue = Task.objects.create(title="Late", deadline=today - timedelta(days=1))
        due_today = Task.objects.create(title="Today", deadline=today)
        soon = Task.objects.create(title="Soon", deadline=today + timedelta(days=3))
        later = Task.objects.create(title="Later", deadline=today + timedelta(days=30))

        self.assertEqual(overdue.due_state, "overdue")
        self.assertEqual(due_today.due_state, "today")
        self.assertEqual(soon.due_state, "soon")
        self.assertEqual(later.due_state, "scheduled")

    def test_a_closed_task_has_no_due_state(self):
        task = Task.objects.create(
            title="Done",
            deadline=timezone.localdate() - timedelta(days=5),
            status="completed",
        )

        self.assertEqual(task.due_state, "")
        self.assertFalse(task.is_overdue)

    def test_days_remaining_counts_from_today(self):
        task = Task.objects.create(
            title="Task", deadline=timezone.localdate() + timedelta(days=4)
        )

        self.assertEqual(task.days_remaining, 4)

    def test_css_class_mapping(self):
        urgent = Task.objects.create(title="Urgent", priority="urgent")
        medium = Task.objects.create(title="Medium", priority="medium")
        started = Task.objects.create(title="Started", status="in_progress")

        self.assertEqual(urgent.priority_css, "urgent")
        self.assertEqual(medium.priority_css, "normal")
        self.assertEqual(started.status_css, "in_progress")

    def test_deadline_label_includes_the_time_when_set(self):
        task = Task.objects.create(
            title="Task",
            deadline=date(2026, 5, 1),
            deadline_time=time(14, 30),
        )

        self.assertIn("14:30", task.deadline_label)


class CascadeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.project = Project.objects.create(name="Project")

    def test_deleting_a_task_removes_its_subtasks_and_history(self):
        parent = Task.objects.create(title="Parent")
        child = Task.objects.create(title="Child", parent=parent)
        TaskStatusChange.objects.create(task=parent, from_status="", to_status="not_started")

        parent.delete()

        self.assertFalse(Task.objects.filter(pk=child.pk).exists())
        self.assertFalse(TaskStatusChange.objects.filter(task_id=parent.pk).exists())

    def test_deleting_a_project_keeps_its_tasks(self):
        task = Task.objects.create(title="Task", project=self.project)

        self.project.delete()

        task.refresh_from_db()
        self.assertIsNone(task.project)

    def test_deleting_a_course_keeps_the_task(self):
        course = Course.objects.create(code="EE100", name="Intro")
        task = Task.objects.create(title="Task", course=course)

        course.delete()

        task.refresh_from_db()
        self.assertIsNone(task.course)


class StatusHistoryTests(TestCase):
    def test_labels_describe_the_change(self):
        task = Task.objects.create(title="Task")
        change = TaskStatusChange.objects.create(
            task=task, from_status="", to_status="not_started"
        )

        self.assertEqual(change.from_label, "Created")
        self.assertEqual(change.to_label, "Not started")
        self.assertEqual(str(change), f"{task.pk}: Created → Not started")
