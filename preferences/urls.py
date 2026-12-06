"""URL routing for the Settings surface."""

from django.urls import path

from . import views

app_name = "preferences"

urlpatterns = [
    path("settings/", views.home, name="home"),
    path("settings/appearance/", views.appearance, name="appearance"),
    path("settings/theme/", views.theme, name="theme"),
    path("settings/notifications/", views.notifications, name="notifications"),
    path("settings/academic/", views.academic, name="academic"),
    path("settings/application/", views.application, name="application"),
    path(
        "settings/password/",
        views.AcademicPasswordChangeView.as_view(),
        name="password",
    ),
]
