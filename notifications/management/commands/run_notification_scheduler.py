"""Server-side notification scheduler.

Run one pass (default) or loop forever. Reminders are only created and
delivered while this command is running, so it is the piece that must be kept
alive by cron, Windows Task Scheduler, systemd or a process manager.

Examples
--------

    python manage.py run_notification_scheduler
    python manage.py run_notification_scheduler --loop --interval 300
    python manage.py run_notification_scheduler --user student --dry-run
"""

from __future__ import annotations

import time

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from notifications.services import run_scheduler

User = get_user_model()


class Command(BaseCommand):
    help = "Create due reminders and deliver pending push notifications."

    def add_arguments(self, parser):
        parser.add_argument(
            "--loop",
            action="store_true",
            help="Keep running, sleeping for --interval seconds between passes.",
        )
        parser.add_argument(
            "--interval",
            type=int,
            default=300,
            help="Seconds between passes in loop mode (default: 300).",
        )
        parser.add_argument(
            "--user",
            dest="username",
            default=None,
            help="Limit collection to a single username (useful for testing).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would happen without creating or sending anything.",
        )
        parser.add_argument(
            "--no-collect", action="store_true", help="Skip reminder collection."
        )
        parser.add_argument(
            "--no-deliver", action="store_true", help="Skip push delivery."
        )

    def handle(self, *args, **options):
        user = None
        username = options.get("username")
        if username:
            user = User.objects.filter(username=username).first()
            if user is None:
                raise CommandError(f"No user named {username!r}.")

        collect = not options["no_collect"]
        deliver = not options["no_deliver"]
        dry_run = options["dry_run"]

        def pass_once():
            summary = run_scheduler(
                user=user, collect=collect, deliver=deliver, dry_run=dry_run
            )
            self._report(summary)

        if not options["loop"]:
            pass_once()
            return

        interval = max(5, options["interval"])
        self.stdout.write(
            self.style.NOTICE(
                f"Scheduler running every {interval}s. Press Ctrl+C to stop."
            )
        )
        try:
            while True:
                pass_once()
                time.sleep(interval)
        except KeyboardInterrupt:
            self.stdout.write(self.style.NOTICE("Scheduler stopped."))

    def _report(self, summary: dict) -> None:
        collect = summary.get("collect")
        deliver = summary.get("deliver")
        if collect:
            self.stdout.write(
                "collect: "
                f"candidates={collect['candidates']} "
                f"created={collect['created']} "
                f"duplicates_prevented={collect['duplicates_prevented']}"
                + (" (dry run)" if collect.get("dry_run") else "")
            )
        if deliver:
            self.stdout.write(
                "deliver: "
                f"processed={deliver['processed']} "
                f"sent={deliver['sent']} "
                f"failed={deliver['failed']} "
                f"skipped={deliver['skipped']} "
                f"still_pending={deliver['pending']}"
            )
