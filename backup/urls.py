"""URL routing for backup, restore and data export."""

from django.urls import path

from . import views

app_name = "backup"

urlpatterns = [
    path("backup/", views.backup_list, name="list"),
    path("backup/create/", views.backup_create, name="create"),
    path("backup/export/", views.export, name="export"),
    path("backup/<str:name>/download/", views.backup_download, name="download"),
    path("backup/<str:name>/delete/", views.backup_delete, name="delete"),
    path("backup/<str:name>/restore/", views.backup_restore, name="restore"),
]
