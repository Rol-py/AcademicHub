"""Tests for the backup management commands."""

from __future__ import annotations

import json
import shutil
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from academics.models import Course
from backup.services import list_backups


class BackupCommandTestCase(TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hub-backups-cmd-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.live = self.tmp / "live.sqlite3"
        self.live.write_bytes(b"live-database-placeholder")

        self.settings_override = override_settings(
            BACKUP_DIR=self.tmp / "backups",
            BACKUP_DATABASE_PATH=self.live,
        )
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)


class BackupDatabaseCommandTests(BackupCommandTestCase):
    def test_creates_a_backup(self):
        out = StringIO()

        call_command("backup_database", stdout=out)

        self.assertIn("Created", out.getvalue())
        self.assertEqual(len(list_backups()), 1)

    def test_accepts_a_custom_prefix(self):
        call_command("backup_database", "--prefix", "nightly", stdout=StringIO())

        self.assertTrue(list_backups()[0]["name"].startswith("nightly"))


class RestoreDatabaseCommandTests(BackupCommandTestCase):
    def test_refuses_to_run_without_yes(self):
        call_command("backup_database", stdout=StringIO())
        name = list_backups()[0]["name"]

        with self.assertRaises(CommandError):
            call_command("restore_database", name, stdout=StringIO())

    def test_restores_with_yes_and_reports_the_safety_copy(self):
        call_command("backup_database", stdout=StringIO())
        name = list_backups()[0]["name"]
        self.live.write_bytes(b"changed")

        out = StringIO()
        call_command("restore_database", name, "--yes", stdout=out)

        self.assertIn("Restored", out.getvalue())
        self.assertIn("Safety backup", out.getvalue())
        self.assertEqual(self.live.read_bytes(), Path(list_backups()[0]["path"]).read_bytes())


class ExportDataCommandTests(BackupCommandTestCase):
    def test_writes_to_stdout_by_default(self):
        Course.objects.create(code="EE321", name="Electrical Machines II")
        out = StringIO()

        call_command("export_data", stdout=out)

        payload = json.loads(out.getvalue())
        self.assertIn("academics.course", {row["model"] for row in payload})

    def test_writes_to_a_file_with_output(self):
        target = self.tmp / "export.json"

        call_command("export_data", "--output", str(target), stdout=StringIO())

        self.assertTrue(target.is_file())
        json.loads(target.read_text(encoding="utf-8"))
