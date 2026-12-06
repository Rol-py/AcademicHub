"""Tests for the dashboard, navigation registry and planned modules."""

from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from django.views.defaults import permission_denied, server_error

from academics.models import AcademicEvent, Course, TimetableSession, Venue
from journal.models import Activity, CRNote, Capture
from planner.models import StudySession
from tasks.models import Project, Task

from .navigation import MODULES, NAV_ITEMS
from .search import GROUP_LIMIT, search_all
from .views import module_placeholder

User = get_user_model()

PASSWORD = "Phase1-Demo-Pass-2026"

EXPECTED_LABELS = [
    "Dashboard",
    "My Timetable",
    "Academic Calendar",
    "Study Planner",
    "CR Notebook",
    "Quick Capture",
    "Experience Journal",
    "Notifications",
    "Tasks and Projects",
    "Study Materials",
    "Analytics",
    "Data & Backup",
    "Settings",
]


class AccessControlTests(TestCase):
    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('dashboard:home')}",
        )

    def test_new_module_pages_require_login(self):
        for name in ("tasks:home", "studymaterials:home", "preferences:home"):
            with self.subTest(name=name):
                response = self.client.get(reverse(name))

                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse("accounts:login")))


class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="student",
            email="student@example.com",
            password=PASSWORD,
            first_name="Aarav",
        )

    def setUp(self):
        self.client.force_login(self.user)

    def test_dashboard_renders(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard/home.html")
        self.assertContains(response, "<title>Dashboard · Academic Hub</title>", html=False)
        self.assertContains(response, "Today at a glance")
        self.assertContains(response, "Aarav")

    def test_greeting_matches_the_time_of_day(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertRegex(
            response.content.decode(),
            r"Good (morning|afternoon|evening), Aarav",
        )

    def test_sidebar_contains_all_planned_destinations(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertEqual(len(response.context["nav_items"]), 13)
        for label in EXPECTED_LABELS:
            with self.subTest(label=label):
                self.assertContains(response, label, html=True)

    def test_every_navigation_url_resolves(self):
        response = self.client.get(reverse("dashboard:home"))

        for item in response.context["nav_items"]:
            with self.subTest(item=item["label"]):
                self.assertTrue(item["url"].startswith("/"))
                self.assertEqual(self.client.get(item["url"]).status_code, 200)

    def test_dashboard_nav_item_is_marked_active(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(response, 'aria-current="page"')
        active = [item for item in response.context["nav_items"] if item["active"]]
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["label"], "Dashboard")

    def test_sidebar_icons_expose_hover_tooltips(self):
        response = self.client.get(reverse("dashboard:home"))

        for item in response.context["nav_items"]:
            with self.subTest(item=item["label"]):
                self.assertContains(
                    response,
                    'data-tooltip="%s"' % escape(item["label"]),
                )

    def test_sidebar_labels_are_visible_by_default(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(
            response,
            '<span class="nav-link__label">Dashboard</span>',
            html=False,
        )
        self.assertContains(response, '<span class="brand__text">', html=False)
        self.assertContains(
            response,
            '<p class="sidebar__note">v%s</p>' % settings.APP_VERSION,
            html=False,
        )

    def test_topbar_toggles_the_labelled_sidebar(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(
            response,
            'class="icon-btn topbar__menu" data-nav-open aria-controls="sidebar"',
            html=False,
        )
        self.assertContains(response, 'aria-label="Toggle navigation"', html=False)

    def test_sidebar_has_no_phase_branding(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertNotContains(response, "Phase 7")
        self.assertNotContains(response, "Local-first")

    def test_footer_renders_the_encom_credit(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(response, "coded with love")
        self.assertContains(response, "♥")
        self.assertContains(response, "Encom")
        self.assertContains(response, "2026")
        self.assertContains(response, 'class="app-footer__heart"')

    def test_every_destination_is_live(self):
        response = self.client.get(reverse("dashboard:home"))

        available = [item for item in response.context["nav_items"] if item["available"]]
        self.assertEqual(
            [item["label"] for item in available],
            EXPECTED_LABELS,
        )
        self.assertNotContains(response, "Soon")

    def test_dashboard_shows_the_phase_four_checklist(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(response, "Secure sign-in enabled")
        self.assertContains(response, "Timetable connected")
        self.assertContains(response, "First study block planned")
        self.assertContains(response, "CR notebook record added")
        self.assertContains(response, "Phase 4 checklist")

    def test_dashboard_shows_study_planner_panels(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(response, "Study planner")
        self.assertContains(response, "Today and next up")
        self.assertContains(response, "Study time by course")

    def test_dashboard_shows_phase_four_panels(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertContains(response, "Journal and class duties")
        self.assertContains(response, "Follow-ups that need you")
        self.assertContains(response, "Write it down before you lose it")
        self.assertContains(response, "Unsorted captures")

    def test_dashboard_quick_capture_posts_to_the_journal(self):
        response = self.client.post(
            reverse("journal:capture_quick"),
            {"content": "Remember the lab coat", "category": "reminder", "next": "/"},
            follow=True,
        )

        self.assertRedirects(response, reverse("dashboard:home"))
        capture = Capture.objects.get()
        self.assertEqual(capture.content, "Remember the lab coat")
        self.assertEqual(capture.category, "reminder")
        self.assertEqual(capture.status, "inbox")
        self.assertContains(response, "Unsorted captures")

        inbox = self.client.get(reverse("journal:capture_list"))
        self.assertContains(inbox, "Remember the lab coat")

    def test_dashboard_tracks_coming_lectures_with_actions(self):
        # Timetable sessions are Monday to Friday, so use this week's Monday
        # rather than the real date when the suite happens to run on a weekend.
        session_date = timezone.localdate() - timedelta(days=timezone.localdate().weekday())
        course = Course.objects.create(code="EE321", name="Electrical Machines II")
        venue = Venue.objects.create(name="Lab 2")
        TimetableSession.objects.create(
            course=course,
            venue=venue,
            day=session_date.weekday(),
            start_time=time(8, 0),
            end_time=time(9, 0),
        )
        morning = datetime.combine(session_date, time(7, 0))

        with patch("journal.lectures.timezone.localtime", return_value=morning):
            response = self.client.get(reverse("dashboard:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Coming events")
        self.assertContains(response, "Lectures to track")
        self.assertContains(response, "Attended")
        self.assertContains(response, "Cancelled")
        activity = Activity.objects.get(activity_type="lecture")
        self.assertEqual(activity.status, "planned")
        self.assertEqual(response.context["lecture_week"]["pending"], 1)
        self.assertContains(response, "Pending lectures")

    def test_lecture_outcome_post_returns_to_dashboard(self):
        session_date = timezone.localdate() - timedelta(days=timezone.localdate().weekday())
        course = Course.objects.create(code="EE321", name="Electrical Machines II")
        venue = Venue.objects.create(name="Lab 2")
        TimetableSession.objects.create(
            course=course,
            venue=venue,
            day=session_date.weekday(),
            start_time=time(8, 0),
            end_time=time(9, 0),
        )
        morning = datetime.combine(session_date, time(7, 0))
        with patch("journal.lectures.timezone.localtime", return_value=morning):
            self.client.get(reverse("dashboard:home"))
        activity = Activity.objects.get(activity_type="lecture")

        response = self.client.post(
            reverse("journal:activity_status", args=[activity.pk, "completed"]),
            {"next": reverse("dashboard:home")},
        )

        self.assertRedirects(response, reverse("dashboard:home"))
        activity.refresh_from_db()
        self.assertEqual(activity.status, "completed")

    def test_workspace_placeholder_grid_is_replaced_by_lecture_summary(self):
        response = self.client.get(reverse("dashboard:home"))

        self.assertNotContains(response, "Your workspace")
        self.assertContains(response, "Lecture sessions")
        self.assertContains(response, "Pending lectures")


class GlobalSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="searcher", password=PASSWORD)
        cls.course = Course.objects.create(code="EE321", name="Electrical Machines II")
        cls.venue = Venue.objects.create(name="Lab 2", building="Engineering")
        TimetableSession.objects.create(
            course=cls.course,
            venue=cls.venue,
            day=0,
            start_time=time(8, 0),
            end_time=time(9, 0),
        )
        AcademicEvent.objects.create(
            title="CAT 2", event_type="cat", course=cls.course, date=date(2026, 11, 20)
        )
        StudySession.objects.create(
            course=cls.course,
            title="Problem set 3",
            date=date(2026, 11, 16),
            start_time=time(18, 0),
            end_time=time(19, 0),
        )
        CRNote.objects.create(title="Collect lab scripts", date=date(2026, 11, 16))
        Capture.objects.create(content="Buy a new lab coat")
        Activity.objects.create(
            title="Group revision",
            activity_type="group_discussion",
            date=date(2026, 11, 16),
            learning="Understood torque control",
        )
        Activity.objects.create(
            title="Submit the form",
            activity_type="personal_task",
            date=date(2026, 11, 16),
        )

    def setUp(self):
        self.client.force_login(self.user)

    def test_search_requires_login(self):
        self.client.logout()

        response = self.client.get(reverse("dashboard:search"), {"q": "lab"})

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("accounts:login")))

    def test_search_page_renders_without_a_query(self):
        response = self.client.get(reverse("dashboard:search"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard/search.html")
        self.assertContains(response, "Search your workspace")

    def test_search_all_returns_nothing_for_a_blank_query(self):
        self.assertEqual(search_all(""), [])
        self.assertEqual(search_all("   "), [])

    def test_search_matches_across_several_groups(self):
        response = self.client.get(reverse("dashboard:search"), {"q": "lab"})

        self.assertEqual(response.status_code, 200)
        with_results = {group["key"] for group in response.context["groups"] if group["results"]}
        self.assertIn("timetable", with_results)
        self.assertIn("notebook", with_results)
        self.assertIn("capture", with_results)
        self.assertGreater(response.context["total_results"], 0)

    def test_search_matches_a_course_code(self):
        groups = {group["key"]: group for group in search_all("EE321")}

        self.assertEqual(groups["courses"]["total"], 1)
        self.assertEqual(groups["timetable"]["total"], 1)
        self.assertEqual(groups["study"]["total"], 1)

    def test_search_matches_a_journal_reflection(self):
        groups = {group["key"]: group for group in search_all("torque")}

        self.assertEqual(groups["journal"]["total"], 1)
        self.assertEqual(groups["journal"]["results"][0]["title"], "Group revision")

    def test_personal_tasks_are_searched_separately_from_the_journal(self):
        groups = {group["key"]: group for group in search_all("Submit the form")}

        self.assertEqual(groups["personal_tasks"]["total"], 1)
        self.assertEqual(groups["journal"]["total"], 0)
        self.assertEqual(groups["tasks"]["total"], 0)


class TaskAndProjectSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="searcher", password=PASSWORD)
        cls.project = Project.objects.create(name="Embedded systems build")
        cls.task = Task.objects.create(
            title="Write the lab report",
            description="Include the oscilloscope readings.",
            project=cls.project,
        )

    def setUp(self):
        self.client.force_login(self.user)

    def test_tasks_and_projects_have_their_own_groups(self):
        groups = {group["key"]: group for group in search_all("lab report")}

        self.assertEqual(groups["tasks"]["total"], 1)
        self.assertEqual(groups["tasks"]["results"][0]["title"], "Write the lab report")
        self.assertEqual(groups["tasks"]["results"][0]["url"], self.task.get_absolute_url())

    def test_a_project_name_matches_its_tasks(self):
        groups = {group["key"]: group for group in search_all("Embedded systems")}

        self.assertEqual(groups["projects"]["total"], 1)
        self.assertEqual(groups["tasks"]["total"], 1)

    def test_task_description_is_searchable(self):
        groups = {group["key"]: group for group in search_all("oscilloscope")}

        self.assertEqual(groups["tasks"]["total"], 1)

    def test_each_group_is_capped(self):
        for index in range(GROUP_LIMIT + 3):
            Course.objects.create(code=f"ZZ{index:03d}", name="Shared keyword course")

        groups = {group["key"]: group for group in search_all("Shared keyword")}

        self.assertEqual(groups["courses"]["total"], GROUP_LIMIT + 3)
        self.assertEqual(len(groups["courses"]["results"]), GROUP_LIMIT)
        self.assertTrue(groups["courses"]["truncated"])

    def test_no_matches_shows_the_empty_state(self):
        response = self.client.get(
            reverse("dashboard:search"), {"q": "zzzzz-no-such-thing"}
        )

        self.assertEqual(response.context["total_results"], 0)
        self.assertContains(response, "No matches")


class ModulePlaceholderTests(TestCase):
    """The placeholder machinery is kept, but every module is now live."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="student",
            password=PASSWORD,
        )

    def setUp(self):
        self.client.force_login(self.user)

    def test_there_are_no_placeholder_modules(self):
        self.assertEqual(MODULES, {})

    def test_planner_page_marks_its_own_navigation_item_active(self):
        response = self.client.get(reverse("planner:week"))

        self.assertEqual(response.status_code, 200)
        active = [item for item in response.context["nav_items"] if item["active"]]
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["label"], "Study Planner")

    def test_placeholder_view_still_guards_unknown_slugs(self):
        request = RequestFactory().get("/not-a-real-module/")
        request.user = self.user

        with self.assertRaises(Http404):
            module_placeholder(request, slug="not-a-real-module")

    def test_unknown_module_returns_404(self):
        response = self.client.get("/not-a-real-module/")

        self.assertEqual(response.status_code, 404)

    def test_module_urls_are_stable(self):
        self.assertEqual(reverse("academics:timetable"), "/timetable/")
        self.assertEqual(reverse("academics:calendar"), "/calendar/")
        self.assertEqual(reverse("tasks:home"), "/tasks/")
        self.assertEqual(reverse("studymaterials:home"), "/materials/")
        self.assertEqual(reverse("preferences:home"), "/settings/")
        self.assertEqual(reverse("planner:week"), "/planner/")
        self.assertEqual(reverse("planner:day_today"), "/planner/day/")
        self.assertEqual(reverse("journal:notebook_list"), "/notebook/")
        self.assertEqual(reverse("journal:capture_list"), "/capture/")
        self.assertEqual(reverse("journal:activity_list"), "/journal/")


class NavigationRegistryTests(SimpleTestCase):
    def test_registry_has_thirteen_unique_destinations(self):
        self.assertEqual(len(NAV_ITEMS), 13)
        self.assertEqual(len({item.slug for item in NAV_ITEMS}), 13)
        self.assertEqual([item.label for item in NAV_ITEMS], EXPECTED_LABELS)

    def test_every_destination_is_live(self):
        available = [item for item in NAV_ITEMS if item.available]
        self.assertEqual(
            [item.slug for item in available],
            [
                "dashboard",
                "timetable",
                "calendar",
                "planner",
                "notebook",
                "capture",
                "journal",
                "notifications",
                "tasks",
                "materials",
                "analytics",
                "backup",
                "settings",
            ],
        )

    def test_every_icon_is_defined(self):
        icon_names = {item.icon for item in NAV_ITEMS}
        self.assertEqual(
            icon_names,
            {
                "dashboard",
                "timetable",
                "calendar",
                "planner",
                "notebook",
                "capture",
                "journal",
                "bell",
                "tasks",
                "book",
                "analytics",
                "database",
                "settings",
            },
        )


class ErrorPageTests(TestCase):
    """The custom 403/404/500 templates used when DEBUG is off."""

    def test_custom_404_template_is_used_when_debug_is_off(self):
        with override_settings(DEBUG=False):
            response = self.client.get("/definitely-not-a-page/")

        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "We could not find that page", status_code=404)

    def test_custom_403_template_renders(self):
        request = RequestFactory().get("/blocked/")

        response = permission_denied(request, PermissionDenied("not allowed"))

        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "You do not have permission to do that", status_code=403)

    def test_custom_500_template_renders(self):
        request = RequestFactory().get("/boom/")

        response = server_error(request)

        self.assertEqual(response.status_code, 500)
        self.assertContains(response, "Something went wrong", status_code=500)


class ProjectConfigurationTests(SimpleTestCase):
    def test_database_is_sqlite(self):
        self.assertEqual(
            settings.DATABASES["default"]["ENGINE"],
            "django.db.backends.sqlite3",
        )

    def test_secret_key_is_not_a_placeholder(self):
        self.assertGreaterEqual(len(settings.SECRET_KEY), 40)
        self.assertNotIn("replace-this", settings.SECRET_KEY)

    def test_auth_redirects_are_configured(self):
        self.assertEqual(settings.LOGIN_URL, "accounts:login")
        self.assertEqual(settings.LOGIN_REDIRECT_URL, "dashboard:home")
        self.assertEqual(settings.LOGOUT_REDIRECT_URL, "accounts:login")

    def test_templates_and_static_directories_are_registered(self):
        self.assertIn(settings.BASE_DIR / "templates", settings.TEMPLATES[0]["DIRS"])
        self.assertIn(settings.BASE_DIR / "static", settings.STATICFILES_DIRS)
