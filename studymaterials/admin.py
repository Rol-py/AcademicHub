"""Admin registration for study materials."""

from django.contrib import admin

from .models import StudyMaterial


@admin.register(StudyMaterial)
class StudyMaterialAdmin(admin.ModelAdmin):
    list_display = ("name", "color", "created_at", "updated_at")
    list_filter = ("color",)
    search_fields = ("name", "drive_url")
    ordering = ("name", "pk")
