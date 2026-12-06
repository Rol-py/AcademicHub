"""Forms for academic management, with consistent styling and validation."""

from __future__ import annotations

from django import forms

from .models import AcademicEvent, Course, Lecturer, TimetableSession, Venue


class StyledFormMixin:
    """Apply the workspace input styling to every widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", "checkbox__input")
                continue
            classes = widget.attrs.get("class", "")
            widget.attrs["class"] = f"{classes} input".strip()
            if isinstance(widget, forms.Textarea):
                widget.attrs.setdefault("rows", 4)
            if isinstance(widget, forms.Select):
                widget.attrs.setdefault("class", "input input--select")
            if field.required:
                widget.attrs.setdefault("aria-required", "true")


class TimetableSessionForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = TimetableSession
        fields = ("course", "day", "start_time", "end_time", "venue", "notes")
        widgets = {
            "start_time": forms.TimeInput(
                format="%H:%M",
                attrs={"type": "time", "step": "300", "min": "07:00", "max": "20:00"},
            ),
            "end_time": forms.TimeInput(
                format="%H:%M",
                attrs={"type": "time", "step": "300", "min": "07:00", "max": "20:00"},
            ),
            "notes": forms.TextInput(attrs={"placeholder": "Optional note, e.g. week A only"}),
        }
        help_texts = {
            "start_time": "Between 07:00 and 20:00.",
            "end_time": "Must be after the start time.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = Course.objects.order_by("code")
        self.fields["venue"].queryset = Venue.objects.order_by("name")
        self.fields["course"].empty_label = "Choose a course"
        self.fields["venue"].empty_label = "Choose a venue"
        self.fields["day"].choices = TimetableSession._meta.get_field("day").choices


class CourseForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Course
        fields = ("code", "name", "credits", "lecturer", "description")
        widgets = {
            "code": forms.TextInput(
                attrs={"placeholder": "EE321", "autocapitalize": "characters"}
            ),
            "name": forms.TextInput(attrs={"placeholder": "Electrical Machines II"}),
            "credits": forms.NumberInput(attrs={"min": 0, "max": 60, "step": 1}),
            "description": forms.Textarea(
                attrs={"placeholder": "Optional: topics, assessment weighting or notes."}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["lecturer"].queryset = Lecturer.objects.order_by("name")
        self.fields["lecturer"].empty_label = "Not assigned"


class LecturerForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Lecturer
        fields = ("name", "email", "department", "phone")
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Dr A. Mwangi"}),
            "email": forms.EmailInput(attrs={"placeholder": "name@university.ac.ke"}),
            "department": forms.TextInput(attrs={"placeholder": "Electrical Engineering"}),
            "phone": forms.TextInput(attrs={"placeholder": "Optional"}),
        }


class VenueForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Venue
        fields = ("name", "building", "capacity")
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Room 204"}),
            "building": forms.TextInput(attrs={"placeholder": "Main block"}),
            "capacity": forms.NumberInput(attrs={"min": 1, "step": 1}),
        }


class AcademicEventForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = AcademicEvent
        fields = (
            "title",
            "event_type",
            "course",
            "date",
            "start_time",
            "end_time",
            "location",
            "notes",
        )
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "CAT 2 — Electrical Machines"}),
            "date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "start_time": forms.TimeInput(
                format="%H:%M", attrs={"type": "time", "step": "300"}
            ),
            "end_time": forms.TimeInput(
                format="%H:%M", attrs={"type": "time", "step": "300"}
            ),
            "location": forms.TextInput(attrs={"placeholder": "Room 204"}),
            "notes": forms.Textarea(attrs={"placeholder": "Optional details or submission notes."}),
        }
        help_texts = {
            "date": "The day the CAT, test, assignment, exam or deadline falls on.",
            "start_time": "Optional. Leave both times blank for an all-day item.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = Course.objects.order_by("code")
        self.fields["course"].empty_label = "No specific course"
        if not self.instance.pk and not self.initial.get("date"):
            self.fields["date"].initial = None
