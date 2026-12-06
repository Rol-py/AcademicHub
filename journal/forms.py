"""Forms for CR notes, quick capture, activities and reflections."""

from __future__ import annotations

from django import forms
from django.utils import timezone

from academics.forms import StyledFormMixin
from academics.models import AcademicEvent, Course, Lecturer, TimetableSession
from planner.models import StudySession

from .models import (
    Activity,
    CRNote,
    Capture,
)


class CRNoteForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = CRNote
        fields = (
            "title",
            "category",
            "description",
            "date",
            "course",
            "lecturer",
            "priority",
            "status",
            "follow_up_date",
        )
        widgets = {
            "title": forms.TextInput(
                attrs={"placeholder": "e.g. Lab group change for Thursday"}
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 6,
                    "placeholder": (
                        "Record the instruction, announcement or decision, and "
                        "anything the class needs to act on."
                    ),
                }
            ),
            "date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "follow_up_date": forms.DateInput(
                format="%Y-%m-%d", attrs={"type": "date"}
            ),
        }
        help_texts = {
            "date": "The day the instruction, announcement or meeting happened.",
            "follow_up_date": "Optional. When should this be checked or closed?",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = Course.objects.order_by("code")
        self.fields["course"].empty_label = "No specific course"
        self.fields["lecturer"].queryset = Lecturer.objects.order_by("name")
        self.fields["lecturer"].empty_label = "No specific lecturer"
        if not self.is_bound and not self.instance.pk:
            self.initial.setdefault("date", timezone.localdate())
            self.initial.setdefault("status", "open")
            self.initial.setdefault("priority", "normal")


class CaptureForm(StyledFormMixin, forms.ModelForm):
    """The only form needed for quick capture: write it down, sort it later."""

    class Meta:
        model = Capture
        fields = ("content", "category")
        widgets = {
            "content": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": (
                        "An idea, reminder, academic note or task for later…"
                    ),
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound and not self.instance.pk:
            self.initial.setdefault("category", "idea")
        self.fields["content"].label = "Capture"
        self.fields["category"].label = "Type"


class ActivityForm(StyledFormMixin, forms.ModelForm):
    """Create or edit an activity without touching its status or reflection."""

    class Meta:
        model = Activity
        fields = (
            "title",
            "activity_type",
            "course",
            "date",
            "start_time",
            "end_time",
            "location",
            "timetable_session",
            "academic_event",
            "study_session",
        )
        widgets = {
            "title": forms.TextInput(
                attrs={"placeholder": "e.g. Group discussion — project scope"}
            ),
            "date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "start_time": forms.TimeInput(
                format="%H:%M", attrs={"type": "time", "step": "300"}
            ),
            "end_time": forms.TimeInput(
                format="%H:%M", attrs={"type": "time", "step": "300"}
            ),
            "location": forms.TextInput(attrs={"placeholder": "Room, venue or online"}),
            "timetable_session": forms.HiddenInput(),
            "academic_event": forms.HiddenInput(),
            "study_session": forms.HiddenInput(),
        }
        help_texts = {
            "date": "The day the activity is scheduled for.",
            "start_time": "Optional. Leave both times blank for an all-day activity.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = Course.objects.order_by("code")
        self.fields["course"].empty_label = "No specific course"
        self.fields["timetable_session"].queryset = (
            TimetableSession.objects.select_related("course", "venue").order_by(
                "day", "start_time"
            )
        )
        self.fields["academic_event"].queryset = AcademicEvent.objects.order_by(
            "date", "title"
        )
        self.fields["study_session"].queryset = StudySession.objects.order_by(
            "date", "start_time"
        )
        for name in ("timetable_session", "academic_event", "study_session"):
            self.fields[name].required = False
            self.fields[name].widget.attrs.pop("class", None)
        if not self.is_bound and not self.instance.pk:
            self.initial.setdefault("date", timezone.localdate())


class ReflectionForm(StyledFormMixin, forms.ModelForm):
    """The optional experience reflection. Completing an event never requires it."""

    class Meta:
        model = Activity
        fields = (
            "accomplished",
            "learning",
            "challenges",
            "improvements",
            "additional_notes",
        )
        widgets = {
            "accomplished": forms.Textarea(
                attrs={"rows": 3, "placeholder": "What actually moved forward?"}
            ),
            "learning": forms.Textarea(
                attrs={"rows": 3, "placeholder": "Knowledge, insight or experience gained."}
            ),
            "challenges": forms.Textarea(
                attrs={"rows": 3, "placeholder": "What got in the way?"}
            ),
            "improvements": forms.Textarea(
                attrs={"rows": 3, "placeholder": "One change for next time."}
            ),
            "additional_notes": forms.Textarea(attrs={"rows": 3}),
        }
        labels = {
            "accomplished": "1. What did you accomplish?",
            "learning": "2. What knowledge or experience did you gain?",
            "challenges": "3. What challenges did you encounter?",
            "improvements": "4. What should you improve next time?",
            "additional_notes": "5. Additional notes",
        }


class ActivityRescheduleForm(StyledFormMixin, forms.Form):
    """Choose a new date for an activity and keep the original as history."""

    new_date = forms.DateField(
        label="New date",
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        help_text="The activity keeps its original date and becomes a rescheduled record.",
    )
    note = forms.CharField(
        required=False,
        label="Reason or note",
        max_length=240,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "Optional: why the new date was chosen.",
            }
        ),
    )

    def __init__(self, *args, activity: Activity, **kwargs):
        self.activity = activity
        super().__init__(*args, **kwargs)

    def clean_new_date(self):
        new_date = self.cleaned_data["new_date"]
        if new_date == self.activity.date:
            raise forms.ValidationError(
                "Choose a different date from the original activity."
            )
        return new_date
