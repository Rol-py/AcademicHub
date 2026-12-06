"""Forms for creating and editing tasks and projects."""

from __future__ import annotations

from django import forms

from academics.forms import StyledFormMixin
from academics.models import Course

from .models import Project, Task


class ProjectForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Project
        fields = (
            "name",
            "description",
            "start_date",
            "target_date",
            "status",
            "priority",
        )
        widgets = {
            "name": forms.TextInput(
                attrs={"placeholder": "e.g. Embedded systems group project"}
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 5,
                    "placeholder": (
                        "What the project delivers, who is involved, and what "
                        "finished looks like."
                    ),
                }
            ),
            "start_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "target_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        }
        help_texts = {
            "start_date": "Optional. When work begins.",
            "target_date": "Optional. The date you are aiming to finish by.",
        }


class TaskForm(StyledFormMixin, forms.ModelForm):
    """Create or edit a task. Subtasks are created through their own form."""

    class Meta:
        model = Task
        fields = (
            "title",
            "description",
            "course",
            "project",
            "start_date",
            "deadline",
            "deadline_time",
            "priority",
            "status",
        )
        widgets = {
            "title": forms.TextInput(
                attrs={"placeholder": "e.g. Draft section 2 of the report"}
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 6,
                    "placeholder": (
                        "Break the task down: what exactly has to be produced, "
                        "and what counts as done?"
                    ),
                }
            ),
            "start_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "deadline": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "deadline_time": forms.TimeInput(
                format="%H:%M", attrs={"type": "time", "step": "300"}
            ),
        }
        help_texts = {
            "start_date": "Optional. When you plan to begin.",
            "deadline": "Optional. When the task must be finished.",
            "deadline_time": "Optional. Use with a deadline for a specific due time.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = Course.objects.order_by("code")
        self.fields["course"].empty_label = "No specific course"
        self.fields["project"].queryset = Project.objects.filter(
            is_archived=False
        ).order_by("name")
        self.fields["project"].empty_label = "Not part of a project"


class SubtaskForm(StyledFormMixin, forms.ModelForm):
    """Add one step inside a larger task."""

    class Meta:
        model = Task
        fields = ("title", "deadline", "priority")
        widgets = {
            "title": forms.TextInput(
                attrs={"placeholder": "e.g. Collect the sensor readings"}
            ),
            "deadline": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        }
        help_texts = {
            "deadline": "Optional. A subtask can share the parent's deadline.",
        }

    def __init__(self, *args, parent: Task, **kwargs):
        self.parent = parent
        super().__init__(*args, **kwargs)
        if not self.is_bound and not self.instance.pk:
            if not self.initial.get("deadline") and parent.deadline:
                self.initial["deadline"] = parent.deadline
