"""Authentication forms for Academic Hub."""

from django import forms
from django.contrib.auth.forms import AuthenticationForm


class AcademicAuthenticationForm(AuthenticationForm):
    """Authentication form with widgets styled for the dark sign-in screen."""

    username = forms.CharField(
        label="Username",
        widget=forms.TextInput(
            attrs={
                "class": "input",
                "autofocus": True,
                "autocomplete": "username",
                "placeholder": "your.username",
                "spellcheck": "false",
            }
        ),
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "input",
                "autocomplete": "current-password",
                "placeholder": "Enter your password",
                "data-password-input": "",
            }
        ),
    )
