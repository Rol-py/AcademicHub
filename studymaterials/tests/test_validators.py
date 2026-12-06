"""Tests for Google Drive link validation."""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from ..validators import validate_google_drive_url


class GoogleDriveUrlTests(SimpleTestCase):
    def test_accepts_copied_drive_and_google_docs_links(self):
        links = (
            "https://drive.google.com/file/d/1AbCdEfGhIj/view?usp=sharing",
            "https://drive.google.com/drive/folders/1AbCdEfGhIj?usp=sharing",
            "https://drive.google.com/open?id=1AbCdEfGhIj",
            "https://docs.google.com/document/d/1AbCdEfGhIj/edit",
            "https://docs.google.com/spreadsheets/d/1AbCdEfGhIj/edit#gid=0",
        )

        for link in links:
            with self.subTest(link=link):
                validate_google_drive_url(link)

    def test_blank_values_are_left_to_the_required_field(self):
        self.assertIsNone(validate_google_drive_url(""))
        self.assertIsNone(validate_google_drive_url("   "))

    def test_rejects_other_websites(self):
        for link in (
            "https://example.com/notes.pdf",
            "https://www.youtube.com/watch?v=abc",
            "javascript:alert(1)",
        ):
            with self.subTest(link=link):
                with self.assertRaises(ValidationError):
                    validate_google_drive_url(link)

    def test_rejects_lookalike_hosts(self):
        for link in (
            "https://drive.google.com.example.net/file/d/abc/view",
            "https://drive.google.com@evil.example/file/d/abc/view",
            "https://notdrive.google.com/file/d/abc/view",
        ):
            with self.subTest(link=link):
                with self.assertRaises(ValidationError) as raised:
                    validate_google_drive_url(link)
                self.assertIn("drive.google.com", str(raised.exception))

    def test_requires_https(self):
        with self.assertRaises(ValidationError) as raised:
            validate_google_drive_url("http://drive.google.com/file/d/abc/view")

        self.assertIn("https://", str(raised.exception))

    def test_rejects_bare_drive_home_page(self):
        with self.assertRaises(ValidationError) as raised:
            validate_google_drive_url("https://drive.google.com/")

        self.assertIn("file or folder", str(raised.exception))

    def test_rejects_credentials_and_custom_ports(self):
        for link in (
            "https://user:pass@drive.google.com/file/d/abc/view",
            "https://drive.google.com:8443/file/d/abc/view",
            "https://drive.google.com:notaport/file/d/abc/view",
        ):
            with self.subTest(link=link):
                with self.assertRaises(ValidationError):
                    validate_google_drive_url(link)
