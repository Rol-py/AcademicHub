"""Tests for the backup, restore and export services."""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
from pathlib import Path

from django.test import TestCase, override_settings

from academics.models import Course
from backup.services import (
    NAME_PATTERN,
    BackupError,
    backup_database,
    backup_dir,
    delete_backup,
    export_data,
    list_backups,
    live_database_path,
    resolve_backup,
    restore_database,
    validate_backup,
)


class BackupServiceTestCase(TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hub-backups-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.live = self.tmp / "live.sqlite3"
        self.live.write_bytes(b"live-database-placeholder")

        self.settings_override = override_settings(
            BACKUP_DIR=self.tmp / "backups",
            BACKUP_DATABASE_PATH=self.live,
        )
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)


class BackupCreationTests(BackupServiceTestCase):
    def test_backup_database_writes_a_listed_snapshot(self):
        row = backup_database()

        path = Path(row["path"])
        self.assertTrue(path.is_file())
        self.assertTrue(NAME_PATTERN.match(row["name"]))
        self.assertGreater(row["size_bytes"], 0)
        self.assertIn("size_label", row)

        listing = list_backups()
        self.assertEqual([item["name"] for item in listing], [row["name"]])

    def test_backup_dir_is_created_on_demand(self):
        self.assertFalse(backup_dir().exists())

        backup_database()

        self.assertTrue(backup_dir().is_dir())

    def test_list_backups_is_empty_when_nothing_exists(self):
        self.assertEqual(list_backups(), [])

    def test_prefix_is_sanitised(self):
        row = backup_database(prefix="my workspace/../x")

        self.assertTrue(NAME_PATTERN.match(row["name"]))
        self.assertTrue(row["name"].startswith("my-workspace"))


class ResolveAndDeleteTests(BackupServiceTestCase):
    def test_resolve_rejects_traversal_and_absolute_names(self):
        for name in ("../evil.sqlite3", "..\\evil.sqlite3", "/etc/passwd.sqlite3", "notes.txt", ""):
            with self.subTest(name=name):
                with self.assertRaises(BackupError):
                    resolve_backup(name)

    def test_resolve_reports_a_missing_backup(self):
        with self.assertRaises(BackupError):
            resolve_backup("does-not-exist.sqlite3")

    def test_delete_removes_the_file(self):
        row = backup_database()

        deleted = delete_backup(row["name"])

        self.assertEqual(deleted, row["name"])
        self.assertFalse(Path(row["path"]).exists())


class ValidationTests(BackupServiceTestCase):
    def test_a_real_backup_validates(self):
        row = backup_database()

        validate_backup(Path(row["path"]))

    def test_a_non_database_file_is_rejected(self):
        junk = self.tmp / "junk.sqlite3"
        junk.write_text("this is not a database", encoding="utf-8")

        with self.assertRaises(BackupError):
            validate_backup(junk)

    def test_a_database_missing_expected_tables_is_rejected(self):
        thin = self.tmp / "thin.sqlite3"
        connection = sqlite3.connect(str(thin))
        connection.execute("CREATE TABLE something (id integer)")
        connection.commit()
        connection.close()

        with self.assertRaises(BackupError):
            validate_backup(thin)


class RestoreTests(BackupServiceTestCase):
    def test_restore_replaces_the_destination_and_writes_a_safety_copy(self):
        row = backup_database()
        self.live.write_bytes(b"changed-after-backup")

        result = restore_database(row["name"])

        self.assertEqual(result["restored"], row["name"])
        self.assertIsNotNone(result["safety_backup"])
        self.assertFalse(result["restart_recommended"])
        # The destination now matches the backup byte-for-byte.
        self.assertEqual(self.live.read_bytes(), Path(row["path"]).read_bytes())
        safety = [item for item in list_backups() if item["name"].startswith("pre-restore")]
        self.assertEqual(len(safety), 1)

    def test_restore_can_skip_the_safety_copy(self):
        row = backup_database()

        result = restore_database(row["name"], safety=False)

        self.assertIsNone(result["safety_backup"])
        self.assertEqual(len(list_backups()), 1)

    def test_restore_refuses_an_invalid_candidate_without_touching_data(self):
        bad = backup_dir()
        bad.mkdir(parents=True, exist_ok=True)
        (bad / "broken.sqlite3").write_text("not a database", encoding="utf-8")
        before = self.live.read_bytes()

        with self.assertRaises(BackupError):
            restore_database("broken.sqlite3")

        self.assertEqual(self.live.read_bytes(), before)


class LiveDatabasePathTests(BackupServiceTestCase):
    def test_override_wins(self):
        self.assertEqual(live_database_path(), self.live)

    @override_settings(BACKUP_DATABASE_PATH=None)
    def test_an_in_memory_database_cannot_be_restored(self):
        with self.assertRaises(BackupError):
            live_database_path()


class ExportTests(BackupServiceTestCase):
    def test_export_returns_indented_json_of_user_data(self):
        Course.objects.create(code="EE321", name="Electrical Machines II")

        text, filename = export_data()

        self.assertTrue(filename.startswith("academic-hub-export-"))
        self.assertTrue(filename.endswith(".json"))
        payload = json.loads(text)
        models = {row["model"] for row in payload}
        self.assertIn("academics.course", models)
        # Framework bookkeeping is excluded.
        self.assertNotIn("contenttypes.contenttype", models)
        self.assertNotIn("auth.permission", models)
