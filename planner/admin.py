"""Django admin registration for study blocks."""

from django.contrib import admin

from .models import StudySession


@admin.register(StudySession)
class StudySessionAdmin(admin.ModelAdmin):
    list_display = (
        "course",
        "title",
        "date",
        "start_time",
        "end_time",
        "status",
        "is_recurring",
    )
    list_filter = ("status", "date", "course")
    search_fields = ("title", "objective", "course__code", "course__name")
    autocomplete_fields = ("course", "rescheduled_from")
    date_hierarchy = "date"
    ordering = ("-date", "start_time")

    @admin.display(boolean=True, description="Recurring")
    def is_recurring(self, obj):
        return obj.recurrence_group is not None
