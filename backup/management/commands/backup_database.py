"""``manage.py backup_database`` — take a snapshot of the live database."""

from django.core.management.base import BaseCommand

from backup.services import BackupError, backup_database, backup_dir


class Command(BaseCommand):
    help = "Create a timestamped backup of the SQLite database."

    def add_arguments(self, parser):
        parser.add_argument(
            "--prefix",
            default="academic-hub",
            help="Filename prefix for the backup (default: academic-hub).",
        )

    def handle(self, *args, **options):
        try:
            row = backup_database(prefix=options["prefix"])
        except BackupError as exc:
            self.stderr.write(self.style.ERROR(str(exc)))
            return

        self.stdout.write(f"Backup directory: {backup_dir()}")
        self.stdout.write(
            self.style.SUCCESS(
                f"Created {row['name']} ({row['size_label']})."
            )
        )
