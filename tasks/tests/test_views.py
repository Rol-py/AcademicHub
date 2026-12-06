"""Integration tests for task and project views, status actions and filtering."""

from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from academics.models import Course

from ..models import Project, Task, TaskStatusChange

User = get_user_model()

PASSWORD = "Phase7-Demo-Pass-2026"


class TaskViewTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="student",
            password=PASSWORD,
            first_name="Aarav",
        )
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")
        cls.project = Project.objects.create(name="Embedded systems build", status="active")

    def setUp(self):
        self.client.force_login(self.user)

    def payload(self, **overrides):
        data = {
            "title": "Draft the report",
            "description": "Include the readings.",
            "course": self.course.pk,
            "project": self.project.pk,
            "start_date": "",
            "deadline": "",
            "deadline_time": "",
            "priority": "medium",
            "status": "not_started",
        }
        data.update(overrides)
        return data


class AccessTests(TaskViewTestCase):
    def test_every_task_and_project_page_requires_login(self):
        task = Task.objects.create(title="Task")
        names = [
            reverse("tasks:home"),
            reverse("tasks:create"),
            reverse("tasks:detail", args=[task.pk]),
            reverse("tasks:update", args=[task.pk]),
            reverse("tasks:delete", args=[task.pk]),
            reverse("tasks:project_list"),
            reverse("tasks:project_create"),
            reverse("tasks:project_detail", args=[self.project.pk]),
            reverse("tasks:project_update", args=[self.project.pk]),
            reverse("tasks:project_delete", args=[self.project.pk]),
        ]
        self.client.logout()

        for url in names:
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse("accounts:login")))

    def test_status_action_requires_post(self):
        task = Task.objects.create(title="Task")

        response = self.client.get(reverse("tasks:status", args=[task.pk, "completed"]))

        self.assertEqual(response.status_code, 405)


class TaskCrudTests(TaskViewTestCase):
    def test_dashboard_renders(self):
        Task.objects.create(title="Task")

        response = self.client.get(reverse("tasks:home"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tasks/home.html")
        self.assertIn("summary", response.context)

    def test_create_form_renders(self):
        response = self.client.get(reverse("tasks:create"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tasks/form.html")
        self.assertFalse(response.context["is_edit"])

    def test_creating_a_task_logs_its_creation_and_redirects_to_the_detail(self):
        response = self.client.post(reverse("tasks:create"), self.payload())

        task = Task.objects.get(title="Draft the report")
        self.assertRedirects(response, reverse("tasks:detail", args=[task.pk]))
        self.assertEqual(task.course, self.course)
        self.assertEqual(task.project, self.project)
        self.assertTrue(
            TaskStatusChange.objects.filter(
                task=task, from_status="", to_status="not_started"
            ).exists()
        )

    def test_creating_a_task_without_a_title_is_rejected(self):
        response = self.client.post(reverse("tasks:create"), self.payload(title=""))

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Task.objects.exists())
        self.assertIn("title", response.context["form"].errors)

    def test_create_form_prefills_the_project_from_the_query_string(self):
        response = self.client.get(
            reverse("tasks:create"), {"project": self.project.pk}
        )

        self.assertEqual(response.context["form"].initial["project"], self.project.pk)

    def test_create_form_prefills_the_deadline_from_the_query_string(self):
        response = self.client.get(reverse("tasks:create"), {"date": "2026-05-01"})

        self.assertEqual(
            response.context["form"].initial["deadline"].isoformat(), "2026-05-01"
        )

    def test_detail_page_renders_with_subtasks_and_history(self):
        task = Task.objects.create(title="Parent", project=self.project)
        TaskStatusChange.objects.create(task=task, from_status="", to_status="not_started")
        Task.objects.create(title="Child", parent=task)

        response = self.client.get(reverse("tasks:detail", args=[task.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tasks/detail.html")
        self.assertEqual(list(response.context["subtasks"]), [task.subtasks.first()])

    def test_updating_a_task(self):
        task = Task.objects.create(title="Old title", project=self.project)

        response = self.client.post(
            reverse("tasks:update", args=[task.pk]),
            self.payload(title="New title", priority="high"),
        )

        task.refresh_from_db()
        self.assertRedirects(response, reverse("tasks:detail", args=[task.pk]))
        self.assertEqual(task.title, "New title")
        self.assertEqual(task.priority, "high")

    def test_delete_confirmation_renders_then_deletes_on_post(self):
        task = Task.objects.create(title="Task")
        confirm = self.client.get(reverse("tasks:delete", args=[task.pk]))
        self.assertEqual(confirm.status_code, 200)
        self.assertTemplateUsed(confirm, "tasks/confirm_delete.html")

        response = self.client.post(reverse("tasks:delete", args=[task.pk]))

        self.assertRedirects(response, reverse("tasks:home"))
        self.assertFalse(Task.objects.filter(pk=task.pk).exists())


class StatusTransitionTests(TaskViewTestCase):
    def test_starting_a_task_records_the_change(self):
        task = Task.objects.create(title="Task")

        response = self.client.post(reverse("tasks:status", args=[task.pk, "in_progress"]))

        task.refresh_from_db()
        self.assertRedirects(response, reverse("tasks:detail", args=[task.pk]))
        self.assertEqual(task.status, "in_progress")
        self.assertTrue(
            TaskStatusChange.objects.filter(
                task=task, from_status="not_started", to_status="in_progress"
            ).exists()
        )

    def test_completing_a_task_stamps_the_completion_date(self):
        task = Task.objects.create(title="Task", status="in_progress")

        self.client.post(reverse("tasks:status", args=[task.pk, "completed"]))

        task.refresh_from_db()
        self.assertEqual(task.status, "completed")
        self.assertIsNotNone(task.completed_at)

    def test_reopening_a_task_clears_the_completion_date(self):
        task = Task.objects.create(title="Task", status="completed")

        self.client.post(reverse("tasks:status", args=[task.pk, "not_started"]))

        task.refresh_from_db()
        self.assertEqual(task.status, "not_started")
        self.assertIsNone(task.completed_at)

    def test_an_invalid_transition_is_refused(self):
        task = Task.objects.create(title="Task", status="completed")

        response = self.client.post(
            reverse("tasks:status", args=[task.pk, "in_progress"]), follow=True
        )

        task.refresh_from_db()
        self.assertEqual(task.status, "completed")
        self.assertContains(response, "cannot move from")

    def test_an_unknown_status_is_refused(self):
        task = Task.objects.create(title="Task")

        response = self.client.post(
            reverse("tasks:status", args=[task.pk, "banana"]), follow=True
        )

        task.refresh_from_db()
        self.assertEqual(task.status, "not_started")
        self.assertContains(response, "not valid")

    def test_marking_an_already_closed_task_is_reported(self):
        task = Task.objects.create(title="Task", status="completed")

        response = self.client.post(
            reverse("tasks:status", args=[task.pk, "completed"]), follow=True
        )

        self.assertContains(response, "already completed")


class SubtaskTests(TaskViewTestCase):
    def test_adding_a_subtask_inherits_the_parent_links(self):
        task = Task.objects.create(
            title="Parent", project=self.project, course=self.course
        )

        response = self.client.post(
            reverse("tasks:subtask_create", args=[task.pk]),
            {"title": "Collect readings", "deadline": "", "priority": "medium"},
        )

        subtask = Task.objects.get(title="Collect readings")
        self.assertRedirects(response, reverse("tasks:detail", args=[task.pk]))
        self.assertEqual(subtask.parent, task)
        self.assertEqual(subtask.project, self.project)
        self.assertEqual(subtask.course, self.course)

    def test_subtasks_cannot_be_nested(self):
        parent = Task.objects.create(title="Parent")
        child = Task.objects.create(title="Child", parent=parent)

        response = self.client.post(
            reverse("tasks:subtask_create", args=[child.pk]),
            {"title": "Grandchild", "deadline": "", "priority": "medium"},
            follow=True,
        )

        self.assertFalse(Task.objects.filter(title="Grandchild").exists())
        self.assertContains(response, "cannot be nested")


class TaskFilterTests(TaskViewTestCase):
    def setUp(self):
        super().setUp()
        # Hide completed tasks by default so the filter tests have a clean base.
        from preferences.models import UserPreference

        UserPreference.objects.create(user=self.user, show_completed_tasks=False)
        self.overdue = Task.objects.create(
            title="Overdue task",
            deadline=timezone.localdate() - timedelta(days=1),
            priority="urgent",
        )
        self.open_task = Task.objects.create(title="Open task", status="in_progress")
        self.done = Task.objects.create(
            title="Done task", status="completed", project=self.project
        )

    def titles(self, response):
        return {task.title for task in response.context["tasks"]}

    def test_default_list_respects_the_show_completed_preference(self):
        response = self.client.get(reverse("tasks:home"))

        self.assertEqual(self.titles(response), {"Overdue task", "Open task"})

    def test_status_filter(self):
        response = self.client.get(reverse("tasks:home"), {"status": "completed"})

        self.assertEqual(self.titles(response), {"Done task"})

    def test_priority_filter(self):
        response = self.client.get(reverse("tasks:home"), {"priority": "urgent"})

        self.assertEqual(self.titles(response), {"Overdue task"})

    def test_due_overdue_filter(self):
        response = self.client.get(reverse("tasks:home"), {"due": "overdue"})

        self.assertEqual(self.titles(response), {"Overdue task"})

    def test_project_filter(self):
        response = self.client.get(
            reverse("tasks:home"), {"project": self.project.pk, "status": "completed"}
        )

        self.assertEqual(self.titles(response), {"Done task"})

    def test_search_matches_the_title(self):
        response = self.client.get(reverse("tasks:home"), {"q": "Overdue"})

        self.assertEqual(self.titles(response), {"Overdue task"})


class ProjectCrudTests(TaskViewTestCase):
    def project_payload(self, **overrides):
        data = {
            "name": "New project",
            "description": "What it delivers.",
            "start_date": "",
            "target_date": "",
            "status": "planning",
            "priority": "medium",
        }
        data.update(overrides)
        return data

    def test_project_list_renders(self):
        response = self.client.get(reverse("tasks:project_list"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tasks/project_list.html")

    def test_creating_a_project(self):
        response = self.client.post(reverse("tasks:project_create"), self.project_payload())

        project = Project.objects.get(name="New project")
        self.assertRedirects(response, reverse("tasks:project_detail", args=[project.pk]))

    def test_updating_a_project(self):
        response = self.client.post(
            reverse("tasks:project_update", args=[self.project.pk]),
            self.project_payload(name="Renamed", status="active"),
        )

        self.project.refresh_from_db()
        self.assertRedirects(
            response, reverse("tasks:project_detail", args=[self.project.pk])
        )
        self.assertEqual(self.project.name, "Renamed")
        self.assertEqual(self.project.status, "active")

    def test_archiving_and_restoring_a_project(self):
        self.client.post(reverse("tasks:project_archive", args=[self.project.pk]))
        self.project.refresh_from_db()
        self.assertTrue(self.project.is_archived)

        self.client.post(reverse("tasks:project_archive", args=[self.project.pk]))
        self.project.refresh_from_db()
        self.assertFalse(self.project.is_archived)

    def test_archived_projects_are_hidden_unless_requested(self):
        self.project.is_archived = True
        self.project.save()

        hidden = self.client.get(reverse("tasks:project_list"))
        shown = self.client.get(reverse("tasks:project_list"), {"archived": "1"})

        self.assertNotIn(self.project, hidden.context["projects"])
        self.assertIn(self.project, shown.context["projects"])

    def test_deleting_a_project_keeps_its_tasks(self):
        task = Task.objects.create(title="Kept", project=self.project)

        response = self.client.post(
            reverse("tasks:project_delete", args=[self.project.pk])
        )

        self.assertRedirects(response, reverse("tasks:project_list"))
        task.refresh_from_db()
        self.assertIsNone(task.project)

    def test_project_detail_groups_tasks_by_status(self):
        Task.objects.create(title="Todo", project=self.project, status="not_started")
        Task.objects.create(title="Doing", project=self.project, status="in_progress")
        Task.objects.create(title="Done", project=self.project, status="completed")

        response = self.client.get(
            reverse("tasks:project_detail", args=[self.project.pk])
        )

        columns = {column["key"]: column["tasks"] for column in response.context["columns"]}
        self.assertEqual([t.title for t in columns["not_started"]], ["Todo"])
        self.assertEqual([t.title for t in columns["in_progress"]], ["Doing"])
        self.assertEqual([t.title for t in columns["completed"]], ["Done"])
        self.assertEqual(response.context["project"].progress_percent, 33)


class PreferenceIntegrationTests(TaskViewTestCase):
    def test_new_task_form_uses_the_academic_defaults(self):
        from preferences.models import UserPreference

        UserPreference.objects.create(
            user=self.user, default_task_priority="high", default_task_status="in_progress"
        )

        response = self.client.get(reverse("tasks:create"))

        self.assertEqual(response.context["form"].initial["priority"], "high")
        self.assertEqual(response.context["form"].initial["status"], "in_progress")

    def test_completed_tasks_can_be_hidden_by_preference(self):
        from preferences.models import UserPreference

        UserPreference.objects.create(user=self.user, show_completed_tasks=False)
        Task.objects.create(title="Done", status="completed")
        Task.objects.create(title="Open")

        response = self.client.get(reverse("tasks:home"))

        self.assertEqual({t.title for t in response.context["tasks"]}, {"Open"})
