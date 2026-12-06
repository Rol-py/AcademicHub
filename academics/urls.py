"""URL routing for academic management."""

from django.urls import path

from . import views

app_name = "academics"

urlpatterns = [
    # Timetable
    path("timetable/", views.timetable, name="timetable"),
    path("timetable/add/", views.session_create, name="session_create"),
    path("timetable/import/", views.import_upload, name="import_upload"),
    path("timetable/import/preview/", views.import_preview, name="import_preview"),
    path("timetable/import/cancel/", views.import_cancel, name="import_cancel"),
    path("timetable/sample.xlsx", views.sample_template, name="sample_template"),
    path("timetable/<int:pk>/edit/", views.session_update, name="session_update"),
    path("timetable/<int:pk>/delete/", views.session_delete, name="session_delete"),
    # Courses
    path("courses/", views.course_list, name="course_list"),
    path("courses/add/", views.course_create, name="course_create"),
    path("courses/<int:pk>/edit/", views.course_update, name="course_update"),
    path("courses/<int:pk>/delete/", views.course_delete, name="course_delete"),
    # Lecturers
    path("lecturers/", views.lecturer_list, name="lecturer_list"),
    path("lecturers/add/", views.lecturer_create, name="lecturer_create"),
    path("lecturers/<int:pk>/edit/", views.lecturer_update, name="lecturer_update"),
    path("lecturers/<int:pk>/delete/", views.lecturer_delete, name="lecturer_delete"),
    # Venues
    path("venues/", views.venue_list, name="venue_list"),
    path("venues/add/", views.venue_create, name="venue_create"),
    path("venues/<int:pk>/edit/", views.venue_update, name="venue_update"),
    path("venues/<int:pk>/delete/", views.venue_delete, name="venue_delete"),
    # Calendar and events
    path("calendar/", views.academic_calendar, name="calendar"),
    path("calendar/add/", views.event_create, name="event_create"),
    path("calendar/<int:pk>/edit/", views.event_update, name="event_update"),
    path("calendar/<int:pk>/delete/", views.event_delete, name="event_delete"),
]
