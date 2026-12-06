"""Views for tasks, subtasks and projects."""

from __future__ import annotations

from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from academics.models import Course

from .forms import ProjectForm, SubtaskForm, TaskForm
from .history import log_creation, record_status
from .models import (
    PRIORITY_CHOICES,
    PROJECT_STATUS_CHOICES,
    TASK_OPEN_STATUSES,
    TASK_STATUS_CHOICES,
    Project,
    Task,
)
from .services import (
    attention_tasks,
    overdue_tasks,
    project_summary,
    task_summary,
    upcoming_tasks,
)

#: Direct status transitions offered as buttons.
ALLOWED_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "in_progress": {"not_started"},
    "completed": {"not_started", "in_progress"},
    "cancelled": {"not_started", "in_progress"},
    "not_started": {"in_progress", "completed", "cancelled"},
}

#: Deadline filter options for the task list.
DUE_FILTERS = (
    ("", "Any deadline"),
    ("overdue", "Overdue"),
    ("today", "Due today"),
    ("week", "Due this week"),
    ("none", "No deadline"),
)


def _parse_date(value: str | None):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _next_url(request, fallback: str) -> str:
    """Return a safe local redirect target supplied by a form."""

    candidate = request.POST.get("next") or request.GET.get("next") or ""
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return fallback


def _user_preference(user):
    """Return the user's preferences without writing a row on a GET request."""

    from preferences.models import UserPreference

    return UserPreference.objects.filter(user=user).first()


# ---------------------------------------------------------------------------
# Task dashboard and list
# ---------------------------------------------------------------------------


def _filtered_tasks(request, show_completed: bool):
    tasks = Task.objects.select_related("course", "project", "parent").exclude(
        parent__isnull=False
    )

    query = request.GET.get("q", "").strip()
    selected_status = request.GET.get("status", "").strip()
    selected_priority = request.GET.get("priority", "").strip()
    selected_due = request.GET.get("due", "").strip()
    selected_project = request.GET.get("project", "").strip()
    selected_course = request.GET.get("course", "").strip()

    today = timezone.localdate()

    if selected_status == "open":
        tasks = tasks.filter(status__in=TASK_OPEN_STATUSES)
    elif selected_status in dict(TASK_STATUS_CHOICES):
        tasks = tasks.filter(status=selected_status)
    else:
        selected_status = ""
        if not show_completed:
            tasks = tasks.exclude(status="completed")

    if selected_priority in dict(PRIORITY_CHOICES):
        tasks = tasks.filter(priority=selected_priority)
    else:
        selected_priority = ""

    if selected_due == "overdue":
        tasks = tasks.filter(status__in=TASK_OPEN_STATUSES, deadline__lt=today)
    elif selected_due == "today":
        tasks = tasks.filter(status__in=TASK_OPEN_STATUSES, deadline=today)
    elif selected_due == "week":
        tasks = tasks.filter(
            status__in=TASK_OPEN_STATUSES,
            deadline__gte=today,
            deadline__lte=today + timedelta(days=7),
        )
    elif selected_due == "none":
        tasks = tasks.filter(deadline__isnull=True)
    else:
        selected_due = ""

    if selected_project.isdigit():
        tasks = tasks.filter(project_id=int(selected_project))
    else:
        selected_project = ""

    if selected_course.isdigit():
        tasks = tasks.filter(course_id=int(selected_course))
    else:
        selected_course = ""

    if query:
        tasks = tasks.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(project__name__icontains=query)
            | Q(course__code__icontains=query)
            | Q(course__name__icontains=query)
        )

    filters = {
        "query": query,
        "selected_status": selected_status,
        "selected_priority": selected_priority,
        "selected_due": selected_due,
        "selected_project": selected_project,
        "selected_course": selected_course,
    }
    return tasks, filters


@login_required
def home(request):
    """The task dashboard: figures, the attention list and a filterable list."""

    today = timezone.localdate()
    preference = _user_preference(request.user)
    show_completed = getattr(preference, "show_completed_tasks", True)

    tasks, filters = _filtered_tasks(request, show_completed)
    has_filters = any(
        value
        for key, value in filters.items()
        if key != "selected_status" or value
    )

    context = {
        "tasks_tab": "tasks",
        "tasks": tasks,
        "summary": task_summary(today),
        "project_stats": project_summary(),
        "projects": Project.objects.filter(is_archived=False).order_by("name"),
        "courses": Course.objects.order_by("code"),
        "attention": attention_tasks(today),
        "upcoming": upcoming_tasks(today),
        "overdue": overdue_tasks(today),
        "today": today,
        "status_choices": TASK_STATUS_CHOICES,
        "priority_choices": PRIORITY_CHOICES,
        "due_choices": DUE_FILTERS,
        "show_completed": show_completed,
        "has_filters": has_filters,
        **filters,
    }
    return render(request, "tasks/home.html", context)


@login_required
def task_detail(request, pk: int):
    task = get_object_or_404(
        Task.objects.select_related("course", "project", "parent"), pk=pk
    )
    subtasks = task.subtasks.select_related("course").order_by(
        "status", "deadline", "title"
    )
    context = {
        "tasks_tab": "tasks",
        "task": task,
        "subtasks": subtasks,
        "status_changes": task.status_changes.all(),
        "status_choices": TASK_STATUS_CHOICES,
        "subtask_form": SubtaskForm(parent=task),
    }
    return render(request, "tasks/detail.html", context)


@login_required
def task_create(request):
    initial: dict = {}
    project_id = request.GET.get("project")
    if project_id and str(project_id).isdigit():
        initial["project"] = int(project_id)
    parent_id = request.GET.get("parent")
    if parent_id and str(parent_id).isdigit():
        parent = Task.objects.filter(pk=int(parent_id)).first()
        if parent:
            initial["project"] = parent.project_id

    preference = _user_preference(request.user)
    if preference is not None:
        initial.setdefault("priority", preference.default_task_priority)
        initial.setdefault("status", preference.default_task_status)

    requested_date = _parse_date(request.GET.get("date"))
    if requested_date:
        initial.setdefault("deadline", requested_date)

    form = TaskForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        task = form.save()
        log_creation(task)
        messages.success(request, f"Created task “{task.title}”.")
        return redirect("tasks:detail", pk=task.pk)

    return render(
        request,
        "tasks/form.html",
        {"form": form, "is_edit": False, "task": None, "tasks_tab": "tasks"},
    )


@login_required
def task_update(request, pk: int):
    task = get_object_or_404(Task, pk=pk)
    form = TaskForm(request.POST or None, instance=task)
    if request.method == "POST" and form.is_valid():
        task = form.save()
        messages.success(request, f"Updated “{task.title}”.")
        return redirect("tasks:detail", pk=task.pk)

    return render(
        request,
        "tasks/form.html",
        {"form": form, "is_edit": True, "task": task, "tasks_tab": "tasks"},
    )


@login_required
def task_delete(request, pk: int):
    task = get_object_or_404(Task, pk=pk)
    if request.method == "POST":
        title = task.title
        task.delete()
        messages.success(request, f"Deleted task “{title}”.")
        return redirect("tasks:home")

    return render(
        request,
        "tasks/confirm_delete.html",
        {
            "tasks_tab": "tasks",
            "object": task,
            "title": f"Delete “{task.title}”?",
            "message": (
                "The task, its subtasks and its status history will be "
                "permanently removed."
            ),
            "cancel_url": reverse("tasks:detail", args=[task.pk]),
            "cancel_label": "Keep the task",
            "subtask_count": task.subtask_count,
        },
    )


@login_required
@require_POST
def task_status(request, pk: int, status: str):
    task = get_object_or_404(Task, pk=pk)
    fallback = reverse("tasks:detail", args=[task.pk])

    if status not in dict(TASK_STATUS_CHOICES):
        messages.error(request, "That task status is not valid.")
        return redirect(_next_url(request, fallback))

    if task.status == status:
        messages.info(request, f"“{task.title}” is already {task.status_label.lower()}.")
        return redirect(_next_url(request, fallback))

    allowed_from = ALLOWED_STATUS_TRANSITIONS.get(status, set())
    if task.status not in allowed_from:
        messages.error(
            request,
            (
                f"“{task.title}” cannot move from {task.status_label.lower()} to "
                f"{dict(TASK_STATUS_CHOICES).get(status, status).lower()}."
            ),
        )
        return redirect(_next_url(request, fallback))

    record_status(task, status)
    detail = {
        "in_progress": "started",
        "completed": "marked complete",
        "cancelled": "cancelled",
        "not_started": "reopened",
    }[status]
    if status == "completed":
        messages.success(request, f"“{task.title}” {detail}. The completion date was recorded.")
    elif status == "cancelled":
        messages.warning(request, f"“{task.title}” {detail}.")
    else:
        messages.success(request, f"“{task.title}” {detail}.")
    return redirect(_next_url(request, fallback))


@login_required
def subtask_create(request, pk: int):
    task = get_object_or_404(Task, pk=pk)
    if task.is_subtask:
        messages.info(
            request,
            "Subtasks cannot be nested more than one level deep.",
        )
        return redirect("tasks:detail", pk=task.pk)

    form = SubtaskForm(request.POST or None, parent=task)
    if request.method == "POST" and form.is_valid():
        subtask = form.save(commit=False)
        subtask.parent = task
        subtask.project = task.project
        subtask.course = task.course
        subtask.save()
        log_creation(subtask, note=f"Subtask added to “{task.title}”.")
        messages.success(request, f"Added subtask “{subtask.title}”.")
    elif request.method == "POST":
        messages.error(request, "Enter a title for the subtask.")
    return redirect("tasks:detail", pk=task.pk)


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------


@login_required
def project_list(request):
    show_archived = request.GET.get("archived") == "1"
    projects = Project.objects.all()
    if not show_archived:
        projects = projects.filter(is_archived=False)

    query = request.GET.get("q", "").strip()
    selected_status = request.GET.get("status", "").strip()
    if selected_status in dict(PROJECT_STATUS_CHOICES):
        projects = projects.filter(status=selected_status)
    else:
        selected_status = ""
    if query:
        projects = projects.filter(
            Q(name__icontains=query) | Q(description__icontains=query)
        )

    return render(
        request,
        "tasks/project_list.html",
        {
            "tasks_tab": "projects",
            "projects": projects,
            "query": query,
            "selected_status": selected_status,
            "status_choices": PROJECT_STATUS_CHOICES,
            "show_archived": show_archived,
            "project_stats": project_summary(),
            "archived_count": Project.objects.filter(is_archived=True).count(),
        },
    )


@login_required
def project_detail(request, pk: int):
    project = get_object_or_404(Project, pk=pk)
    tasks = project.tasks.select_related("course", "project").order_by(
        "status", "deadline", "title"
    )
    columns = [
        {
            "key": "not_started",
            "label": "Not started",
            "tasks": [t for t in tasks if t.status == "not_started"],
        },
        {
            "key": "in_progress",
            "label": "In progress",
            "tasks": [t for t in tasks if t.status == "in_progress"],
        },
        {
            "key": "completed",
            "label": "Completed",
            "tasks": [t for t in tasks if t.status == "completed"],
        },
        {
            "key": "cancelled",
            "label": "Cancelled",
            "tasks": [t for t in tasks if t.status == "cancelled"],
        },
    ]
    return render(
        request,
        "tasks/project_detail.html",
        {
            "tasks_tab": "projects",
            "project": project,
            "columns": columns,
            "outstanding": project.tasks.filter(
                status__in=TASK_OPEN_STATUSES
            ).order_by("deadline", "title"),
        },
    )


@login_required
def project_create(request):
    form = ProjectForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        project = form.save()
        messages.success(request, f"Created project “{project.name}”.")
        return redirect("tasks:project_detail", pk=project.pk)

    return render(
        request,
        "tasks/project_form.html",
        {"form": form, "is_edit": False, "project": None, "tasks_tab": "projects"},
    )


@login_required
def project_update(request, pk: int):
    project = get_object_or_404(Project, pk=pk)
    form = ProjectForm(request.POST or None, instance=project)
    if request.method == "POST" and form.is_valid():
        project = form.save()
        messages.success(request, f"Updated “{project.name}”.")
        return redirect("tasks:project_detail", pk=project.pk)

    return render(
        request,
        "tasks/project_form.html",
        {"form": form, "is_edit": True, "project": project, "tasks_tab": "projects"},
    )


@login_required
@require_POST
def project_archive(request, pk: int):
    project = get_object_or_404(Project, pk=pk)
    project.is_archived = not project.is_archived
    project.save(update_fields=["is_archived", "updated_at"])
    if project.is_archived:
        messages.success(request, f"Archived “{project.name}”. Its tasks are kept.")
    else:
        messages.success(request, f"Restored “{project.name}” to the active list.")
    return redirect(_next_url(request, reverse("tasks:project_detail", args=[project.pk])))


@login_required
def project_delete(request, pk: int):
    project = get_object_or_404(Project, pk=pk)
    if request.method == "POST":
        name = project.name
        project.delete()
        messages.success(
            request,
            f"Deleted project “{name}”. Its tasks were kept but are no longer in a project.",
        )
        return redirect("tasks:project_list")

    return render(
        request,
        "tasks/project_confirm_delete.html",
        {
            "tasks_tab": "projects",
            "object": project,
            "title": f"Delete project “{project.name}”?",
            "message": (
                "The project is removed. Its tasks are not deleted — they stay in "
                "your task list without a project."
            ),
            "cancel_url": reverse("tasks:project_detail", args=[project.pk]),
            "cancel_label": "Keep the project",
            "task_count": project.task_count,
        },
    )
