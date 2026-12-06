"""Global search across every phase of the workspace.

One query is matched against courses, the timetable, the academic calendar,
study blocks, the CR notebook, quick captures, tasks, projects, personal-task
journal entries and the experience journal. Results are grouped by source and
each group is capped, so a broad term stays readable.

Notes on honesty:

* The **Tasks** and **Projects** groups search the dedicated
  :class:`tasks.models.Task` and :class:`tasks.models.Project` records.
* Journal activities of type ``personal_task`` are surfaced separately under
  **Personal Tasks**, so the two are never confused.
* There is no separate "engineering" activity type; practical and engineering
  work is recorded as a ``practical`` activity and is found through the journal.
"""

from __future__ import annotations

from django.db.models import Q
from django.urls import reverse

from academics.models import AcademicEvent, Course, TimetableSession
from journal.models import REFLECTION_FIELDS, Activity, CRNote, Capture
from planner.models import StudySession
from tasks.models import Project, Task

#: Maximum results returned per group.
GROUP_LIMIT = 6


def _reflection_filter(query: str) -> Q:
    condition = Q()
    for field in REFLECTION_FIELDS:
        condition |= Q(**{f"{field}__icontains": query})
    return condition


def search_all(query: str, limit: int = GROUP_LIMIT) -> list[dict]:
    """Return grouped results for *query*. Empty when the query is blank."""

    query = (query or "").strip()
    if not query:
        return []

    groups: list[dict] = []

    # Courses ---------------------------------------------------------------
    courses = Course.objects.select_related("lecturer").filter(
        Q(code__icontains=query)
        | Q(name__icontains=query)
        | Q(description__icontains=query)
    )
    groups.append(
        _group(
            "courses",
            "Courses",
            "book",
            courses,
            limit,
            lambda c: {
                "title": f"{c.code} · {c.name}",
                "meta": c.lecturer.name if c.lecturer else "No lecturer assigned",
                "url": reverse("academics:course_update", args=[c.pk]),
            },
        )
    )

    # Timetable -------------------------------------------------------------
    sessions = TimetableSession.objects.select_related("course", "venue").filter(
        Q(course__code__icontains=query)
        | Q(course__name__icontains=query)
        | Q(venue__name__icontains=query)
        | Q(notes__icontains=query)
    )
    groups.append(
        _group(
            "timetable",
            "Timetable",
            "timetable",
            sessions,
            limit,
            lambda s: {
                "title": f"{s.course.code} · {s.get_day_display()}",
                "meta": f"{s.time_label} · {s.venue.name}",
                "url": reverse("academics:session_update", args=[s.pk]),
            },
        )
    )

    # Academic calendar -----------------------------------------------------
    events = AcademicEvent.objects.select_related("course").filter(
        Q(title__icontains=query)
        | Q(location__icontains=query)
        | Q(notes__icontains=query)
        | Q(course__code__icontains=query)
        | Q(course__name__icontains=query)
    )
    groups.append(
        _group(
            "calendar",
            "Academic Calendar",
            "calendar",
            events,
            limit,
            lambda e: {
                "title": e.title,
                "meta": f"{e.type_label} · {e.date:%a %d %b %Y}",
                "url": reverse("academics:event_update", args=[e.pk]),
            },
        )
    )

    # Study sessions --------------------------------------------------------
    blocks = StudySession.objects.select_related("course").filter(
        Q(title__icontains=query)
        | Q(objective__icontains=query)
        | Q(course__code__icontains=query)
        | Q(course__name__icontains=query)
    )
    groups.append(
        _group(
            "study",
            "Study Sessions",
            "planner",
            blocks,
            limit,
            lambda b: {
                "title": b.title,
                "meta": f"{b.course.code} · {b.date:%a %d %b %Y} · {b.status_label}",
                "url": reverse("planner:session_detail", args=[b.pk]),
            },
        )
    )

    # CR notebook -----------------------------------------------------------
    notes = CRNote.objects.select_related("course", "lecturer").filter(
        Q(title__icontains=query)
        | Q(description__icontains=query)
        | Q(course__code__icontains=query)
        | Q(course__name__icontains=query)
        | Q(lecturer__name__icontains=query)
    )
    groups.append(
        _group(
            "notebook",
            "CR Notebook",
            "notebook",
            notes,
            limit,
            lambda n: {
                "title": n.title,
                "meta": f"{n.category_label} · {n.date:%a %d %b %Y} · {n.status_label}",
                "url": reverse("journal:notebook_detail", args=[n.pk]),
            },
        )
    )

    # Quick capture ---------------------------------------------------------
    captures = Capture.objects.filter(Q(content__icontains=query))
    groups.append(
        _group(
            "capture",
            "Quick Capture",
            "capture",
            captures,
            limit,
            lambda c: {
                "title": c.content.splitlines()[0][:80],
                "meta": f"{c.category_label} · {c.status_label}",
                "url": reverse("journal:capture_list"),
            },
        )
    )

    # Tasks -----------------------------------------------------------------
    tasks = Task.objects.select_related("course", "project").filter(
        Q(title__icontains=query)
        | Q(description__icontains=query)
        | Q(project__name__icontains=query)
        | Q(course__code__icontains=query)
        | Q(course__name__icontains=query)
    )
    groups.append(
        _group(
            "tasks",
            "Tasks",
            "tasks",
            tasks,
            limit,
            lambda t: {
                "title": t.title,
                "meta": (
                    f"{t.status_label} · {t.deadline_label}"
                    + (f" · {t.project.name}" if t.project else "")
                ),
                "url": t.get_absolute_url(),
            },
        )
    )

    # Projects --------------------------------------------------------------
    projects = Project.objects.filter(
        Q(name__icontains=query) | Q(description__icontains=query)
    )
    groups.append(
        _group(
            "projects",
            "Projects",
            "target",
            projects,
            limit,
            lambda p: {
                "title": p.name,
                "meta": (
                    f"{p.status_label} · {p.completed_task_count}/{p.task_count} tasks "
                    f"· {p.progress_percent}%"
                ),
                "url": p.get_absolute_url(),
            },
        )
    )

    # Personal tasks (journal activities) -----------------------------------
    personal = Activity.objects.select_related("course").filter(
        activity_type="personal_task"
    ).filter(
        Q(title__icontains=query)
        | Q(location__icontains=query)
        | Q(course__code__icontains=query)
    )
    groups.append(
        _group(
            "personal_tasks",
            "Personal Tasks",
            "journal",
            personal,
            limit,
            lambda a: {
                "title": a.title,
                "meta": f"Personal task · {a.date:%a %d %b %Y} · {a.status_label}",
                "url": reverse("journal:activity_detail", args=[a.pk]),
            },
        )
    )

    # Experience journal (all activities except personal tasks) -------------
    journal = Activity.objects.select_related("course").exclude(
        activity_type="personal_task"
    ).filter(
        Q(title__icontains=query)
        | Q(location__icontains=query)
        | Q(course__code__icontains=query)
        | Q(course__name__icontains=query)
        | _reflection_filter(query)
    )
    groups.append(
        _group(
            "journal",
            "Experience Journal",
            "journal",
            journal,
            limit,
            lambda a: {
                "title": a.title,
                "meta": f"{a.type_label} · {a.date:%a %d %b %Y} · {a.status_label}",
                "url": reverse("journal:activity_detail", args=[a.pk]),
            },
        )
    )

    return groups


def _group(key, label, icon, queryset, limit, mapper) -> dict:
    """Build one result group with a total count and a capped result list."""

    total = queryset.count()
    rows = [mapper(obj) for obj in queryset[:limit]]
    return {
        "key": key,
        "label": label,
        "icon": icon,
        "total": total,
        "results": rows,
        "truncated": total > len(rows),
    }
