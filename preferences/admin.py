"""Admin registration for user preferences."""

from django.contrib import admin

from .models import UserPreference


@admin.register(UserPreference)
class UserPreferenceAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "theme",
        "default_timezone",
        "default_landing_page",
        "show_completed_tasks",
        "updated_at",
    )
    list_filter = ("theme", "default_landing_page", "show_completed_tasks")
    search_fields = ("user__username", "user__email")
    autocomplete_fields = ("user",)
