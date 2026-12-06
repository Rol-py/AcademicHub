"""Tests for the backup, restore and export views."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TransactionTestCase, override_settings
from django.urls import reverse

from backup.services import backup_database, list_backups
from backup.views import RESTORE_PHRASE

User = get_user_model()

PASSWORD = "Phase6-Demo-Pass-2026"


class BackupViewTestCase(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="student", password=PASSWORD)
        self.client.force_login(self.user)
        self.tmp = Path(tempfile.mkdtemp(prefix="hub-backups-views-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.live = self.tmp / "live.sqlite3"
        self.live.write_bytes(b"live-database-placeholder")

        self.settings_override = override_settings(
            BACKUP_DIR=self.tmp / "backups",
            BACKUP_DATABASE_PATH=self.live,
        )
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)


class BackupAccessTests(BackupViewTestCase):
    def test_pages_require_login(self):
        self.client.logout()
        urls = [
            reverse("backup:list"),
            reverse("backup:export"),
            reverse("backup:create"),
        ]

        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse("accounts:login")))


class BackupListAndCreateTests(BackupViewTestCase):
    def test_list_renders_the_empty_state(self):
        response = self.client.get(reverse("backup:list"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "backup/list.html")
        self.assertContains(response, "No backups yet")

    def test_create_takes_a_snapshot_and_redirects(self):
        response = self.client.post(reverse("backup:create"), follow=True)

        self.assertRedirects(response, reverse("backup:list"))
        self.assertEqual(len(list_backups()), 1)
        self.assertContains(response, "Backup created")

    def test_create_is_post_only(self):
        response = self.client.get(reverse("backup:create"))

        self.assertEqual(response.status_code, 405)

    def test_list_shows_existing_backups(self):
        row = backup_database()

        response = self.client.get(reverse("backup:list"))

        self.assertContains(response, row["name"])


class BackupDownloadTests(BackupViewTestCase):
    def test_download_returns_the_file(self):
        row = backup_database()

        response = self.client.get(reverse("backup:download", args=[row["name"]]))

        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])

    def test_download_of_an_unknown_name_is_404(self):
        response = self.client.get(reverse("backup:download", args=["nope.sqlite3"]))

        self.assertEqual(response.status_code, 404)


class BackupDeleteTests(BackupViewTestCase):
    def test_delete_requires_confirmation_then_removes_the_file(self):
        row = backup_database()
        url = reverse("backup:delete", args=[row["name"]])

        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        self.assertTemplateUsed(page, "backup/confirm_delete.html")

        response = self.client.post(url, follow=True)

        self.assertRedirects(response, reverse("backup:list"))
        self.assertEqual(list_backups(), [])

    def test_delete_of_an_unknown_name_is_404(self):
        response = self.client.get(reverse("backup:delete", args=["nope.sqlite3"]))

        self.assertEqual(response.status_code, 404)


class BackupRestoreViewTests(BackupViewTestCase):
    def test_restore_page_explains_the_consequences(self):
        row = backup_database()

        response = self.client.get(reverse("backup:restore", args=[row["name"]]))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "backup/confirm_restore.html")
        self.assertContains(response, RESTORE_PHRASE)
        self.assertContains(response, "pre-restore")

    def test_restore_without_confirmation_is_cancelled(self):
        row = backup_database()

        response = self.client.post(
            reverse("backup:restore", args=[row["name"]]),
            {"confirm_phrase": "nope"},
            follow=True,
        )

        self.assertContains(response, "Restore cancelled")
        self.assertEqual(len(list_backups()), 1)

    def test_restore_with_the_phrase_and_acknowledgement_succeeds(self):
        row = backup_database()
        self.live.write_bytes(b"changed")

        response = self.client.post(
            reverse("backup:restore", args=[row["name"]]),
            {"confirm_phrase": RESTORE_PHRASE, "confirm_acknowledge": "on"},
            follow=True,
        )

        self.assertContains(response, "Restored")
        self.assertEqual(self.live.read_bytes(), Path(row["path"]).read_bytes())


class ExportViewTests(BackupViewTestCase):
    def test_export_returns_a_json_attachment(self):
        response = self.client.get(reverse("backup:export"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("academic-hub-export", response["Content-Disposition"])
