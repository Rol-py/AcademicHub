"""Django admin registration for Phase 4 records."""

from django.contrib import admin

from .models import Activity, ActivityStatusChange, CRNote, Capture


class ActivityStatusChangeInline(admin.TabularInline):
    model = ActivityStatusChange
    extra = 0
    fields = ("from_status", "to_status", "note", "changed_at")
    readonly_fields = ("from_status", "to_status", "note", "changed_at")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(CRNote)
class CRNoteAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "category",
        "priority",
        "status",
        "date",
        "follow_up_date",
        "course",
    )
    list_filter = ("status", "priority", "category", "date")
    search_fields = ("title", "description", "course__code", "lecturer__name")
    autocomplete_fields = ("course", "lecturer")
    date_hierarchy = "date"
    ordering = ("-date", "-created_at")


@admin.register(Capture)
class CaptureAdmin(admin.ModelAdmin):
    list_display = ("__str__", "category", "status", "created_at", "organised_at")
    list_filter = ("status", "category")
    search_fields = ("content",)
    ordering = ("-created_at",)


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "activity_type",
        "course",
        "date",
        "start_time",
        "status",
        "has_reflection",
    )
    list_filter = ("status", "activity_type", "date", "course")
    search_fields = ("title", "location", "course__code", "course__name")
    autocomplete_fields = (
        "course",
        "timetable_session",
        "academic_event",
        "study_session",
        "rescheduled_from",
    )
    date_hierarchy = "date"
    ordering = ("-date", "start_time")
    readonly_fields = ("completed_at", "reflection_updated_at")
    inlines = (ActivityStatusChangeInline,)

    @admin.display(boolean=True, description="Reflection")
    def has_reflection(self, obj):
        return obj.has_reflection


@admin.register(ActivityStatusChange)
class ActivityStatusChangeAdmin(admin.ModelAdmin):
    list_display = ("activity", "from_status", "to_status", "changed_at")
    list_filter = ("from_status", "to_status")
    search_fields = ("activity__title", "note")
    ordering = ("-changed_at",)
    readonly_fields = ("changed_at",)
