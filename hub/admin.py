"""Django admin registration for the redesigned workspace."""

from django.contrib import admin

from .models import (
    Course,
    FinanceProfile,
    Goal,
    GoalStatusEvent,
    Idea,
    NotificationLog,
    PushSubscription,
    StudyMaterial,
    StudySession,
    Task,
    TimetableEntry,
    Transaction,
    UserSettings,
    WorkoutActivity,
    WorkoutDay,
)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "lecturer", "colour", "user")
    search_fields = ("code", "name", "lecturer")
    list_filter = ("user",)
    ordering = ("code",)


@admin.register(TimetableEntry)
class TimetableEntryAdmin(admin.ModelAdmin):
    list_display = ("course", "day", "start_time", "end_time", "venue", "kind")
    list_filter = ("day", "kind", "course")
    search_fields = ("course__code", "venue")


@admin.register(StudySession)
class StudySessionAdmin(admin.ModelAdmin):
    list_display = ("topics", "date", "start_time", "end_time", "status", "user")
    list_filter = ("status", "date", "courses")
    search_fields = ("topics", "courses__code")
    filter_horizontal = ("courses",)


@admin.register(StudyMaterial)
class StudyMaterialAdmin(admin.ModelAdmin):
    list_display = ("semester", "user", "created_at")
    search_fields = ("semester",)


class WorkoutActivityInline(admin.TabularInline):
    model = WorkoutActivity
    extra = 0


@admin.register(WorkoutDay)
class WorkoutDayAdmin(admin.ModelAdmin):
    list_display = ("date", "status", "user", "notes")
    list_filter = ("status", "date")
    inlines = (WorkoutActivityInline,)


@admin.register(Goal)
class GoalAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "status", "start_date", "target_date", "user")
    list_filter = ("status", "category")
    search_fields = ("title", "description")
    date_hierarchy = "target_date"


@admin.register(GoalStatusEvent)
class GoalStatusEventAdmin(admin.ModelAdmin):
    list_display = ("goal", "from_status", "to_status", "occurred_at")
    list_filter = ("to_status",)


@admin.register(Idea)
class IdeaAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "status", "created_at", "user")
    list_filter = ("status", "category")
    search_fields = ("title", "description")


@admin.register(FinanceProfile)
class FinanceProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "opening_balance", "updated_at")


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("description", "kind", "category", "amount", "date", "user")
    list_filter = ("kind", "category", "date")
    search_fields = ("description",)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "due_date", "user")
    list_filter = ("status", "due_date")
    search_fields = ("title",)


@admin.register(UserSettings)
class UserSettingsAdmin(admin.ModelAdmin):
    list_display = ("user", "theme", "accent", "notifications_enabled", "updated_at")


@admin.register(PushSubscription)
class PushSubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "short_label", "is_active", "last_seen_at", "created_at")
    list_filter = ("is_active",)
    search_fields = ("endpoint", "user_agent")


@admin.register(NotificationLog)
class NotificationLogAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "status", "user", "created_at")
    list_filter = ("status", "category")
    search_fields = ("title", "dedupe_key", "error")
    readonly_fields = (
        "user",
        "dedupe_key",
        "category",
        "title",
        "body",
        "status",
        "error",
        "created_at",
    )

    def has_add_permission(self, request):
        return False
