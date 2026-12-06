"""URL routing for the personal study planner."""

from django.urls import path

from . import views

app_name = "planner"

urlpatterns = [
    path("planner/", views.week, name="week"),
    path("planner/day/", views.day_today, name="day_today"),
    path("planner/day/<str:day>/", views.day, name="day"),
    path("planner/add/", views.session_create, name="session_create"),
    path("planner/<int:pk>/", views.session_detail, name="session_detail"),
    path("planner/<int:pk>/edit/", views.session_update, name="session_update"),
    path("planner/<int:pk>/delete/", views.session_delete, name="session_delete"),
    path("planner/<int:pk>/complete/", views.session_complete, name="session_complete"),
    path("planner/<int:pk>/miss/", views.session_miss, name="session_miss"),
    path("planner/<int:pk>/cancel/", views.session_cancel, name="session_cancel"),
    path("planner/<int:pk>/reopen/", views.session_reopen, name="session_reopen"),
    path(
        "planner/<int:pk>/reschedule/",
        views.session_reschedule,
        name="session_reschedule",
    ),
]
