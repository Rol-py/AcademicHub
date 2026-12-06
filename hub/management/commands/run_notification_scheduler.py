"""Run the Web Push notification scheduler.

Typical usage:

    python manage.py run_notification_scheduler          # one pass
    python manage.py run_notification_scheduler --loop   # keep running

On a server, run one pass every minute from cron, systemd or Task Scheduler.
The command is idempotent, so overlapping runs are harmless.
"""

from __future__ import annotations

import time as time_module

from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model

from hub.scheduling import dispatch_due_notifications

User = get_user_model()


class Command(BaseCommand):
    help = "Deliver due study, lecture, task and workout notifications."

    def add_arguments(self, parser):
        parser.add_argument(
            "--loop",
            action="store_true",
            help="Keep running instead of performing a single pass.",
        )
        parser.add_argument(
            "--interval",
            type=int,
            default=60,
            help="Seconds between passes when --loop is used.",
        )
        parser.add_argument(
            "--user",
            help="Limit the run to one username.",
        )

    def handle(self, *args, **options):
        if options["loop"]:
            self.stdout.write("Notification scheduler running. Press Ctrl+C to stop.")
            try:
                while True:
                    self._run_once(options.get("user"))
                    time_module.sleep(max(10, options["interval"]))
            except KeyboardInterrupt:
                self.stdout.write("Notification scheduler stopped.")
        else:
            self._run_once(options.get("user"))

    def _run_once(self, username=None):
        users = User.objects.filter(is_active=True)
        if username:
            users = users.filter(username__iexact=username)
        total_sent = 0
        total_candidates = 0
        for user in users.iterator():
            results = dispatch_due_notifications(user)
            total_candidates += len(results)
            total_sent += sum(1 for result in results if result.sent)
        self.stdout.write(
            self.style.SUCCESS(
                f"Checked {users.count()} user(s): "
                f"{total_candidates} candidate reminder(s), {total_sent} sent."
            )
        )
