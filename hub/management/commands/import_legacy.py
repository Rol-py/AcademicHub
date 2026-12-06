"""Copy the useful records from the previous Academic Hub schema.

The redesign keeps the real university timetable and semester Drive folders
that were already stored. This command reads those legacy tables directly so
the old Django apps can stay retired. It is idempotent and can be run more than
once without duplicating records.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from hub.models import Course, StudyMaterial, StudySession, TimetableEntry, UserSettings

User = get_user_model()


def _table_exists(connection, name: str) -> bool:
    row = connection.execute(
        "select count(*) from sqlite_master where type='table' and name=?", (name,)
    ).fetchone()
    return bool(row and row[0])


class Command(BaseCommand):
    help = "Import the timetable, study folders and study history from the old schema."

    def add_arguments(self, parser):
        parser.add_argument(
            "--username",
            default="admin",
            help="Owner account for the imported records (default: admin).",
        )

    def handle(self, *args, **options):
        username = options["username"]
        try:
            user = User.objects.get(username__iexact=username)
        except User.DoesNotExist as exc:
            raise CommandError(f"User '{username}' does not exist.") from exc

        db_path = settings.DATABASES["default"]["NAME"]
        connection = sqlite3.connect(db_path)
        connection.row_factory = sqlite3.Row
        created = {"courses": 0, "classes": 0, "materials": 0, "study": 0}

        try:
            course_map = self._import_courses(connection, user, created)
            self._import_timetable(connection, user, course_map, created)
            self._import_materials(connection, user, created)
            self._import_study_sessions(connection, user, course_map, created)
            self._import_preferences(connection, user)
        finally:
            connection.close()

        self.stdout.write(
            self.style.SUCCESS(
                "Legacy import complete: "
                f"{created['courses']} course(s), {created['classes']} class(es), "
                f"{created['materials']} material card(s), {created['study']} study session(s)."
            )
        )

    def _import_courses(self, connection, user, created):
        course_map = {}
        if not _table_exists(connection, "academics_course"):
            return course_map
        rows = connection.execute(
            """
            select c.id, c.code, c.name, c.colour, l.name as lecturer
            from academics_course c
            left join academics_lecturer l on l.id = c.lecturer_id
            order by c.id
            """
        ).fetchall()
        for row in rows:
            course, was_created = Course.objects.get_or_create(
                user=user,
                code=(row["code"] or "").strip().upper(),
                defaults={
                    "name": (row["name"] or "").strip(),
                    "lecturer": (row["lecturer"] or "").strip(),
                    "colour": row["colour"] or "",
                },
            )
            if was_created:
                created["courses"] += 1
            course_map[row["id"]] = course
        return course_map

    def _import_timetable(self, connection, user, course_map, created):
        if not _table_exists(connection, "academics_timetablesession"):
            return
        rows = connection.execute(
            """
            select s.id, s.course_id, s.day, s.start_time, s.end_time, s.notes,
                   v.name as venue
            from academics_timetablesession s
            left join academics_venue v on v.id = s.venue_id
            order by s.day, s.start_time
            """
        ).fetchall()
        for row in rows:
            course = course_map.get(row["course_id"])
            if course is None:
                continue
            entry = TimetableEntry.objects.filter(
                user=user,
                course=course,
                day=row["day"],
                start_time=row["start_time"],
                end_time=row["end_time"],
            ).first()
            if entry is None:
                TimetableEntry.objects.create(
                    user=user,
                    course=course,
                    day=row["day"],
                    start_time=row["start_time"],
                    end_time=row["end_time"],
                    venue=(row["venue"] or "").strip(),
                    notes=(row["notes"] or "").strip(),
                )
                created["classes"] += 1

    def _import_materials(self, connection, user, created):
        if not _table_exists(connection, "studymaterials_studymaterial"):
            return
        rows = connection.execute(
            "select name, drive_url from studymaterials_studymaterial order by id"
        ).fetchall()
        for row in rows:
            _, was_created = StudyMaterial.objects.get_or_create(
                user=user,
                semester=(row["name"] or "").strip(),
                defaults={"drive_url": (row["drive_url"] or "").strip()},
            )
            if was_created:
                created["materials"] += 1

    def _import_study_sessions(self, connection, user, course_map, created):
        if not _table_exists(connection, "planner_studysession"):
            return
        rows = connection.execute(
            """
            select id, title, objective, date, start_time, end_time, status,
                   updated_at, course_id
            from planner_studysession
            order by date
            """
        ).fetchall()
        status_map = {
            "planned": "planned",
            "completed": "completed",
            "missed": "missed",
            "cancelled": "missed",
            "rescheduled": "missed",
        }
        for row in rows:
            course = course_map.get(row["course_id"])
            if course is None:
                continue
            topics = (row["title"] or "").strip() or "Study session"
            existing = StudySession.objects.filter(
                user=user,
                topics=topics,
                date=row["date"],
                start_time=row["start_time"],
            ).first()
            if existing is not None:
                continue
            session = StudySession.objects.create(
                user=user,
                topics=topics,
                notes=(row["objective"] or "").strip(),
                date=row["date"],
                start_time=row["start_time"],
                end_time=row["end_time"],
                status=status_map.get(row["status"], "planned"),
            )
            session.courses.add(course)
            if session.status == "completed":
                raw = row["updated_at"]
                try:
                    session.completed_at = timezone.make_aware(
                        datetime.fromisoformat(raw), timezone.get_current_timezone()
                    )
                except (TypeError, ValueError):
                    session.completed_at = timezone.now()
                session.save(update_fields=["completed_at"])
            created["study"] += 1

    def _import_preferences(self, connection, user):
        if not _table_exists(connection, "preferences_userpreference"):
            return
        row = connection.execute(
            "select theme from preferences_userpreference where user_id=?",
            (user.pk,),
        ).fetchone()
        if row is None or not row["theme"]:
            return
        theme_map = {
            "dark": ("dark", "indigo"),
            "light": ("light", "indigo"),
            "cream": ("light", "amber"),
            "azure": ("light", "indigo"),
            "emerald": ("light", "emerald"),
        }
        theme, accent = theme_map.get(row["theme"], ("system", "indigo"))
        settings_obj = UserSettings.for_user(user)
        settings_obj.theme = theme
        settings_obj.accent = accent
        settings_obj.save(update_fields=["theme", "accent", "updated_at"])
