"""URL routing for the CR notebook, quick capture and experience journal."""

from django.urls import path

from . import views

app_name = "journal"

urlpatterns = [
    # CR Notebook
    path("notebook/", views.notebook_list, name="notebook_list"),
    path("notebook/add/", views.notebook_create, name="notebook_create"),
    path("notebook/<int:pk>/", views.notebook_detail, name="notebook_detail"),
    path("notebook/<int:pk>/edit/", views.notebook_update, name="notebook_update"),
    path("notebook/<int:pk>/delete/", views.notebook_delete, name="notebook_delete"),
    path(
        "notebook/<int:pk>/status/<str:status>/",
        views.notebook_status,
        name="notebook_status",
    ),
    # Quick Capture
    path("capture/", views.capture_list, name="capture_list"),
    path("capture/add/", views.capture_create, name="capture_create"),
    path("capture/quick/", views.capture_quick, name="capture_quick"),
    path("capture/<int:pk>/edit/", views.capture_update, name="capture_update"),
    path("capture/<int:pk>/delete/", views.capture_delete, name="capture_delete"),
    path(
        "capture/<int:pk>/status/<str:status>/",
        views.capture_status,
        name="capture_status",
    ),
    # Experience journal
    path("journal/", views.activity_list, name="activity_list"),
    path("journal/add/", views.activity_create, name="activity_create"),
    path("journal/<int:pk>/", views.activity_detail, name="activity_detail"),
    path("journal/<int:pk>/edit/", views.activity_update, name="activity_update"),
    path("journal/<int:pk>/delete/", views.activity_delete, name="activity_delete"),
    path(
        "journal/<int:pk>/reflect/",
        views.activity_reflect,
        name="activity_reflect",
    ),
    path(
        "journal/<int:pk>/reschedule/",
        views.activity_reschedule,
        name="activity_reschedule",
    ),
    path(
        "journal/<int:pk>/status/<str:status>/",
        views.activity_status,
        name="activity_status",
    ),
]
