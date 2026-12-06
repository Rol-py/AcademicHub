"""Forms for creating, editing and planning study blocks."""

from __future__ import annotations

import uuid
from datetime import timedelta

from django import forms
from django.utils import timezone

from academics.forms import StyledFormMixin
from academics.models import Course

from .conflicts import format_conflicts, session_conflicts
from .models import STUDY_DAY_CHOICES, StudySession
from .recurrence import (
    MAX_RECURRENCE_DAYS,
    MAX_RECURRENCE_SESSIONS,
    build_recurrence_dates,
)

REPEAT_CHOICES = (
    ("none", "Does not repeat"),
    ("weekly", "Repeats weekly"),
)


class WeekdayCheckboxSelect(forms.CheckboxSelectMultiple):
    """Apply the workspace checkbox class to every weekday option."""

    def create_option(
        self, name, value, label, selected, index, subindex=None, attrs=None
    ):
        option = super().create_option(
            name, value, label, selected, index, subindex, attrs
        )
        option["attrs"].setdefault("class", "checkbox__input")
        return option


class StudySessionForm(StyledFormMixin, forms.ModelForm):
    """Edit a single planned study block."""

    class Meta:
        model = StudySession
        fields = ("course", "title", "date", "start_time", "end_time", "objective")
        widgets = {
            "title": forms.TextInput(
                attrs={"placeholder": "Problem set 3 — eigenvalues"}
            ),
            "date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "start_time": forms.TimeInput(
                format="%H:%M", attrs={"type": "time", "step": "900"}
            ),
            "end_time": forms.TimeInput(
                format="%H:%M", attrs={"type": "time", "step": "900"}
            ),
            "objective": forms.Textarea(
                attrs={
                    "placeholder": (
                        "What do you intend to work through? For example: finish "
                        "questions 1–6, then review the worked examples."
                    )
                }
            ),
        }
        help_texts = {
            "date": "The day this study block happens.",
            "start_time": "Study blocks can run from 06:00 to 22:00.",
            "end_time": "Must be after the start time.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = Course.objects.order_by("code")
        self.fields["course"].empty_label = "Choose a course"
        if not self.is_bound and not self.initial.get("date") and not self.instance.pk:
            self.initial["date"] = timezone.localdate()
        self._defer_conflict_check = False

    def clean(self):
        cleaned = super().clean()
        if not self._defer_conflict_check:
            self._check_conflicts(cleaned)
        return cleaned

    def _should_check_conflicts(self, cleaned) -> bool:
        if not all(
            (
                cleaned.get("course"),
                cleaned.get("date"),
                cleaned.get("start_time"),
                cleaned.get("end_time"),
            )
        ):
            return False
        if cleaned["end_time"] <= cleaned["start_time"]:
            return False
        if self.instance.pk and self.instance.status != "planned":
            return False
        return True

    def _conflicts_for(self, cleaned, on_date=None):
        block = StudySession(
            pk=self.instance.pk,
            course=cleaned.get("course"),
            title=cleaned.get("title") or "",
            date=on_date or cleaned.get("date"),
            start_time=cleaned.get("start_time"),
            end_time=cleaned.get("end_time"),
            status="planned",
        )
        return session_conflicts(block)

    def _check_conflicts(self, cleaned) -> None:
        if not self._should_check_conflicts(cleaned):
            return
        conflicts = self._conflicts_for(cleaned)
        if conflicts:
            self.add_error("start_time", format_conflicts(conflicts))


class StudySessionCreateForm(StudySessionForm):
    """Create one block, or expand a weekly plan into dated occurrences."""

    repeat = forms.ChoiceField(
        choices=REPEAT_CHOICES,
        initial="none",
        required=True,
        label="Repeat",
        widget=forms.Select(attrs={"data-repeat-select": ""}),
    )
    repeat_weekdays = forms.MultipleChoiceField(
        choices=STUDY_DAY_CHOICES,
        required=False,
        label="Repeat on",
        widget=WeekdayCheckboxSelect,
    )
    repeat_until = forms.DateField(
        required=False,
        label="Repeat until",
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        help_text="The last date this weekly plan may create a block.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        weekday_widget = self.fields["repeat_weekdays"].widget
        weekday_widget.attrs.pop("class", None)
        self.order_fields(
            [
                "course",
                "title",
                "date",
                "start_time",
                "end_time",
                "repeat",
                "repeat_weekdays",
                "repeat_until",
                "objective",
            ]
        )
        if not self.is_bound:
            if not self.initial.get("date"):
                self.initial["date"] = timezone.localdate()
            if not self.initial.get("repeat_until"):
                self.initial["repeat_until"] = timezone.localdate() + timedelta(
                    days=28
                )
        self.saved_sessions: list[StudySession] = []

    def clean(self):
        # The base form only knows about one date. Recurring plans are checked
        # here, occurrence by occurrence, before anything is written.
        self._defer_conflict_check = True
        cleaned = super().clean()
        self._defer_conflict_check = False

        start = cleaned.get("start_time")
        end = cleaned.get("end_time")
        first_date = cleaned.get("date")
        if not first_date or not start or not end or end <= start:
            return cleaned

        repeat = cleaned.get("repeat") or "none"
        if repeat == "weekly":
            weekdays = cleaned.get("repeat_weekdays") or []
            until = cleaned.get("repeat_until")

            if not weekdays:
                self.add_error(
                    "repeat_weekdays",
                    "Choose at least one day for a weekly plan.",
                )
            if until is None:
                self.add_error(
                    "repeat_until",
                    "Choose the last date for this weekly plan.",
                )
            elif until < first_date:
                self.add_error(
                    "repeat_until",
                    "The last date must be on or after the first date.",
                )
            elif (until - first_date).days > MAX_RECURRENCE_DAYS:
                self.add_error(
                    "repeat_until",
                    f"Keep a weekly plan to {MAX_RECURRENCE_DAYS} days or less.",
                )

            if self.errors:
                return cleaned

            dates = build_recurrence_dates(first_date, weekdays, until)
            if not dates:
                self.add_error(
                    "repeat_weekdays",
                    "No dates in this range fall on the selected days.",
                )
                return cleaned
            if len(dates) > MAX_RECURRENCE_SESSIONS:
                self.add_error(
                    "repeat_until",
                    (
                        f"This plan would create {len(dates)} blocks. "
                        f"The limit is {MAX_RECURRENCE_SESSIONS}."
                    ),
                )
                return cleaned
        else:
            dates = [first_date]

        conflicts = []
        for occurrence in dates:
            items = self._conflicts_for(cleaned, on_date=occurrence)
            if items:
                conflicts.append((occurrence, items))

        if conflicts:
            for occurrence, items in conflicts[:4]:
                self.add_error(
                    None,
                    f"{occurrence:%a %d %b}: {format_conflicts(items)}",
                )
            if len(conflicts) > 4:
                self.add_error(
                    None,
                    (
                        f"…and {len(conflicts) - 4} more conflicting "
                        "occurrence(s). Adjust the repeat days or times."
                    ),
                )

        return cleaned

    def save(self, commit=True):
        """Create the block(s) and return the first created session."""

        data = self.cleaned_data
        repeat = data.get("repeat") or "none"
        common = {
            "course": data["course"],
            "title": data["title"],
            "objective": data.get("objective", ""),
            "start_time": data["start_time"],
            "end_time": data["end_time"],
        }

        if repeat != "weekly":
            session = StudySession(date=data["date"], **common)
            session.save()
            self.saved_sessions = [session]
            return session

        group = uuid.uuid4()
        dates = build_recurrence_dates(
            data["date"], data["repeat_weekdays"], data["repeat_until"]
        )
        sessions = []
        for occurrence in dates:
            session = StudySession(
                date=occurrence,
                recurrence_group=group,
                **common,
            )
            session.save()
            sessions.append(session)

        self.saved_sessions = sessions
        return sessions[0] if sessions else None
