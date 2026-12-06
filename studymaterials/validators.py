"""Validation for the Google Drive links saved on study-material cards."""

from __future__ import annotations

from urllib.parse import urlsplit

from django.core.exceptions import ValidationError

#: Copied links to Drive files and to Google Docs-style files use these hosts.
ALLOWED_HOSTS = frozenset({"drive.google.com", "docs.google.com"})


def validate_google_drive_url(value: str) -> None:
    """Accept a copied Google Drive file/folder link and reject everything else.

    No request is made to Google here — this only checks the shape of the URL so
    a card cannot point at an unrelated site (or at a lookalike host such as
    ``drive.google.com.example.net``).
    """

    if not value or not value.strip():
        return

    candidate = value.strip()
    try:
        parts = urlsplit(candidate)
        port = parts.port
    except ValueError:
        raise ValidationError("Enter a valid Google Drive link.") from None

    if parts.scheme.lower() != "https":
        raise ValidationError("Google Drive links must start with https://.")
    if port not in (None, 443):
        raise ValidationError("Use the standard https:// Google Drive link.")
    if (parts.hostname or "").lower() not in ALLOWED_HOSTS:
        raise ValidationError("Enter a link from drive.google.com or docs.google.com.")
    if parts.username or parts.password:
        raise ValidationError("Paste the link without any login details.")
    if not parts.path.strip("/"):
        raise ValidationError("Paste a link to a file or folder, not the Drive home page.")
