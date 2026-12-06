"""Form for the evening daily review."""

from __future__ import annotations

from django import forms

from academics.forms import StyledFormMixin

from .models import REVIEW_FIELDS, REVIEW_PROMPTS, DailyReview


class DailyReviewForm(StyledFormMixin, forms.ModelForm):
    """The six free-text prompts written during the evening review."""

    class Meta:
        model = DailyReview
        fields = REVIEW_FIELDS
        labels = {field: REVIEW_PROMPTS[field] for field in REVIEW_FIELDS}
        widgets = {
            field: forms.Textarea(attrs={"rows": 3}) for field in REVIEW_FIELDS
        }
