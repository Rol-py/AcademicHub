"""Django admin registration for academic records."""

from django.contrib import admin

from .models import AcademicEvent, Course, Lecturer, TimetableSession, Venue


@admin.register(Lecturer)
class LecturerAdmin(admin.ModelAdmin):
    list_display = ("name", "department", "email")
    search_fields = ("name", "department", "email")
    ordering = ("name",)


@admin.register(Venue)
class VenueAdmin(admin.ModelAdmin):
    list_display = ("name", "building", "capacity")
    search_fields = ("name", "building")
    ordering = ("name",)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "credits", "lecturer", "colour")
    list_filter = ("credits",)
    search_fields = ("code", "name")
    autocomplete_fields = ("lecturer",)
    ordering = ("code",)


@admin.register(TimetableSession)
class TimetableSessionAdmin(admin.ModelAdmin):
    list_display = ("course", "day", "start_time", "end_time", "venue")
    list_filter = ("day", "venue", "course")
    search_fields = ("course__code", "course__name", "venue__name")
    autocomplete_fields = ("course", "venue")
    ordering = ("day", "start_time")


@admin.register(AcademicEvent)
class AcademicEventAdmin(admin.ModelAdmin):
    list_display = ("title", "event_type", "course", "date", "start_time")
    list_filter = ("event_type", "date", "course")
    search_fields = ("title", "notes", "course__code")
    autocomplete_fields = ("course",)
    date_hierarchy = "date"
    ordering = ("date", "start_time")
