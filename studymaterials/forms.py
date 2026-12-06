"""The two-field form used to add and edit study materials."""

from __future__ import annotations

from django import forms

from academics.forms import StyledFormMixin

from .models import StudyMaterial


class StudyMaterialForm(StyledFormMixin, forms.ModelForm):
    """Only the card name and the copied Drive link are editable."""

    class Meta:
        model = StudyMaterial
        fields = ("name", "drive_url")
        labels = {"drive_url": "Google Drive link"}
        widgets = {
            "name": forms.TextInput(
                attrs={"placeholder": "e.g. Week 4 lecture slides"}
            ),
            "drive_url": forms.URLInput(
                attrs={
                    "placeholder": "https://drive.google.com/file/d/.../view",
                    "inputmode": "url",
                    "autocomplete": "off",
                    "spellcheck": "false",
                }
            ),
        }
        help_texts = {
            "name": "This is the text shown on the card.",
            "drive_url": "Paste a copied link to a file or folder on Google Drive.",
        }
        error_messages = {
            "name": {"required": "Enter a name for the card."},
            "drive_url": {"required": "Paste a Google Drive link."},
        }
