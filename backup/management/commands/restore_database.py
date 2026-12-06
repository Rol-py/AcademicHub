"""``manage.py restore_database`` — replace the database with a backup.

A restore is destructive, so it refuses to run unless ``--yes`` is passed, and it
writes a ``pre-restore`` safety backup first.
"""

from django.core.management.base import BaseCommand, CommandError

from backup.services import BackupError, restore_database


class Command(BaseCommand):
    help = "Restore the SQLite database from a named backup (requires --yes)."

    def add_arguments(self, parser):
        parser.add_argument("name", help="Backup filename, e.g. academic-hub-20260101-120000.sqlite3")
        parser.add_argument(
            "--yes",
            action="store_true",
            help="Confirm the destructive restore. Without it, nothing happens.",
        )
        parser.add_argument(
            "--no-safety",
            action="store_true",
            help="Skip the automatic pre-restore safety backup (not recommended).",
        )

    def handle(self, *args, **options):
        if not options["yes"]:
            raise CommandError(
                "Refusing to restore without --yes. This replaces your live "
                "database. Take a backup first and pass --yes to continue."
            )

        try:
            result = restore_database(
                options["name"], safety=not options["no_safety"]
            )
        except BackupError as exc:
            self.stderr.write(self.style.ERROR(str(exc)))
            return

        if result["safety_backup"]:
            self.stdout.write(
                f"Safety backup written first: {result['safety_backup']}"
            )
        self.stdout.write(self.style.SUCCESS(f"Restored {result['restored']}."))
        if result["restart_recommended"]:
            self.stdout.write(
                "Restart the server so every worker reconnects to the new file."
            )
