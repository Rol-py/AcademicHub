"""Admin registration for tasks and projects."""

from django.contrib import admin

from .models import Project, Task, TaskStatusChange


class TaskStatusChangeInline(admin.TabularInline):
    model = TaskStatusChange
    extra = 0
    readonly_fields = ("from_status", "to_status", "note", "changed_at")
    can_delete = False


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "status",
        "priority",
        "target_date",
        "is_archived",
        "updated_at",
    )
    list_filter = ("status", "priority", "is_archived")
    search_fields = ("name", "description")
    ordering = ("is_archived", "name")


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "status",
        "priority",
        "deadline",
        "project",
        "course",
        "is_subtask",
    )
    list_filter = ("status", "priority", "project", "course")
    search_fields = ("title", "description")
    date_hierarchy = "deadline"
    inlines = (TaskStatusChangeInline,)
    autocomplete_fields = ("project", "course")
    raw_id_fields = ("parent",)


@admin.register(TaskStatusChange)
class TaskStatusChangeAdmin(admin.ModelAdmin):
    list_display = ("task", "from_status", "to_status", "changed_at")
    list_filter = ("to_status",)
    search_fields = ("task__title", "note")
    readonly_fields = ("task", "from_status", "to_status", "note", "changed_at")

    def has_add_permission(self, request):
        return False
