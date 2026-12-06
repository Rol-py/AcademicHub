"""Single source of truth for workspace navigation and module status."""

from dataclasses import dataclass


@dataclass(frozen=True)
class NavItem:
    """A destination in the primary sidebar."""

    label: str
    slug: str
    icon: str
    url_name: str
    description: str
    available: bool = False
    active_prefixes: tuple[str, ...] = ()


NAV_ITEMS: tuple[NavItem, ...] = (
    NavItem(
        label="Dashboard",
        slug="dashboard",
        icon="dashboard",
        url_name="dashboard:home",
        description="Your daily overview of classes, tasks and study momentum.",
        available=True,
        active_prefixes=("/search/",),
    ),
    NavItem(
        label="My Timetable",
        slug="timetable",
        icon="timetable",
        url_name="academics:timetable",
        description="Your weekly class schedule, rooms and teaching staff in one grid.",
        available=True,
        active_prefixes=("/timetable/", "/courses/", "/lecturers/", "/venues/"),
    ),
    NavItem(
        label="Academic Calendar",
        slug="calendar",
        icon="calendar",
        url_name="academics:calendar",
        description="Semester dates, holidays, exam windows and deadlines on one timeline.",
        available=True,
        active_prefixes=("/calendar/",),
    ),
    NavItem(
        label="Study Planner",
        slug="planner",
        icon="planner",
        url_name="planner:week",
        description="Plan focused study blocks around your real timetable and weekly goals.",
        available=True,
        active_prefixes=("/planner/",),
    ),
    NavItem(
        label="CR Notebook",
        slug="notebook",
        icon="notebook",
        url_name="journal:notebook_list",
        description="Lecturer instructions, announcements, follow-ups and class duties.",
        available=True,
        active_prefixes=("/notebook/",),
    ),
    NavItem(
        label="Quick Capture",
        slug="capture",
        icon="capture",
        url_name="journal:capture_list",
        description="Save a thought, reminder or task the moment it appears.",
        available=True,
        active_prefixes=("/capture/",),
    ),
    NavItem(
        label="Experience Journal",
        slug="journal",
        icon="journal",
        url_name="journal:activity_list",
        description="Record what happened and what you learned from each activity.",
        available=True,
        active_prefixes=("/journal/",),
    ),
    NavItem(
        label="Notifications",
        slug="notifications",
        icon="bell",
        url_name="notifications:list",
        description="Reminders, morning briefings, evening reviews and delivery history.",
        available=True,
        active_prefixes=("/notifications/",),
    ),
    NavItem(
        label="Tasks and Projects",
        slug="tasks",
        icon="tasks",
        url_name="tasks:home",
        description="Track coursework, group projects and personal deadlines.",
        available=True,
        active_prefixes=("/tasks/", "/projects/"),
    ),
    NavItem(
        label="Study Materials",
        slug="materials",
        icon="book",
        url_name="studymaterials:home",
        description="Colourful shortcuts to the Drive files and folders you use most.",
        available=True,
        active_prefixes=("/materials/",),
    ),
    NavItem(
        label="Analytics",
        slug="analytics",
        icon="analytics",
        url_name="analytics:home",
        description="Understand study habits, completion rates and time allocation.",
        available=True,
        active_prefixes=("/analytics/",),
    ),
    NavItem(
        label="Data & Backup",
        slug="backup",
        icon="database",
        url_name="backup:list",
        description="Back up, restore and export your workspace data.",
        available=True,
        active_prefixes=("/backup/",),
    ),
    NavItem(
        label="Settings",
        slug="settings",
        icon="settings",
        url_name="preferences:home",
        description="Profile details, workspace preferences and account security.",
        available=True,
        active_prefixes=("/settings/",),
    ),
)

#: Modules that are intentionally placeholders. Phase 7 made every destination
#: live, so this registry is now empty; the machinery is kept so a future module
#: can be announced before it is built.
MODULES: dict[str, NavItem] = {
    item.slug: item for item in NAV_ITEMS if not item.available
}
