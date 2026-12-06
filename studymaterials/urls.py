"""URL routing for study materials."""

from django.urls import path

from . import views

app_name = "studymaterials"

urlpatterns = [
    path("materials/", views.home, name="home"),
    path("materials/add/", views.material_create, name="create"),
    path("materials/<int:pk>/edit/", views.material_update, name="update"),
    path("materials/<int:pk>/delete/", views.material_delete, name="delete"),
]
