"""``manage.py export_data`` — export the whole database as JSON."""

from pathlib import Path

from django.core.management.base import BaseCommand

from backup.services import export_data


class Command(BaseCommand):
    help = "Export the workspace data as indented JSON."

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            "-o",
            help="Write to this file instead of standard output.",
        )

    def handle(self, *args, **options):
        text, default_name = export_data()
        output = options.get("output")
        if output:
            target = Path(output)
            target.write_text(text, encoding="utf-8")
            self.stdout.write(
                self.style.SUCCESS(f"Wrote {default_name} data to {target}.")
            )
        else:
            self.stdout.write(text)
