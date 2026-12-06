"""URL routing for tasks, subtasks and projects."""

from django.urls import path

from . import views

app_name = "tasks"

urlpatterns = [
    # Tasks
    path("tasks/", views.home, name="home"),
    path("tasks/add/", views.task_create, name="create"),
    path("tasks/<int:pk>/", views.task_detail, name="detail"),
    path("tasks/<int:pk>/edit/", views.task_update, name="update"),
    path("tasks/<int:pk>/delete/", views.task_delete, name="delete"),
    path("tasks/<int:pk>/status/<str:status>/", views.task_status, name="status"),
    path("tasks/<int:pk>/subtasks/add/", views.subtask_create, name="subtask_create"),
    # Projects
    path("projects/", views.project_list, name="project_list"),
    path("projects/add/", views.project_create, name="project_create"),
    path("projects/<int:pk>/", views.project_detail, name="project_detail"),
    path("projects/<int:pk>/edit/", views.project_update, name="project_update"),
    path("projects/<int:pk>/archive/", views.project_archive, name="project_archive"),
    path("projects/<int:pk>/delete/", views.project_delete, name="project_delete"),
]
