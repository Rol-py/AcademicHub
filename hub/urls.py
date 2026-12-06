"""API routes for Academic Hub."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("academics/courses", views.CourseViewSet, basename="course")
router.register("academics/timetable", views.TimetableEntryViewSet, basename="timetable")
router.register(
    "academics/study-sessions", views.StudySessionViewSet, basename="study-session"
)
router.register("academics/materials", views.StudyMaterialViewSet, basename="material")
router.register("workouts/activities", views.WorkoutActivityViewSet, basename="workout-activity")
router.register("workouts", views.WorkoutDayViewSet, basename="workout-day")
router.register("goals", views.GoalViewSet, basename="goal")
router.register("ideas", views.IdeaViewSet, basename="idea")
router.register("money/transactions", views.TransactionViewSet, basename="transaction")
router.register("tasks", views.TaskViewSet, basename="task")

urlpatterns = [
    path("auth/login/", views.LoginView.as_view(), name="login"),
    path("auth/register/", views.RegisterView.as_view(), name="register"),
    path("auth/me/", views.MeView.as_view(), name="me"),
    path("auth/logout/", views.LogoutView.as_view(), name="logout"),
    path("overview/", views.OverviewView.as_view(), name="overview"),
    path("settings/", views.SettingsView.as_view(), name="settings"),
    path("money/profile/", views.MoneyProfileView.as_view(), name="money-profile"),
    path("money/summary/", views.MoneySummaryView.as_view(), name="money-summary"),
    path("notifications/config/", views.NotificationConfigView.as_view(), name="notification-config"),
    path("notifications/subscribe/", views.PushSubscribeView.as_view(), name="notification-subscribe"),
    path("notifications/unsubscribe/", views.PushUnsubscribeView.as_view(), name="notification-unsubscribe"),
    path("notifications/test/", views.NotificationTestView.as_view(), name="notification-test"),
    path("notifications/status/", views.NotificationStatusView.as_view(), name="notification-status"),
    path("notifications/check/", views.ScheduleCheckView.as_view(), name="notification-check"),
    path("", include(router.urls)),
]
