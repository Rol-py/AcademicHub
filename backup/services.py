"""Database backup, restore and data export for the Academic Hub.

The workspace stores everything in one SQLite file. This module takes consistent
copies of that file while the server is running, verifies a candidate before it
is ever trusted, keeps a safety copy before any restore, and can export the whole
database as portable JSON.

Design rules:

* **Nothing destructive without a safety net.** A restore always writes a
  ``pre-restore`` backup first and rolls back to it if the copy fails.
* **Validate before trusting.** A candidate backup must pass SQLite's
  ``integrity_check`` and contain the tables this project expects.
* **Never escape the backup directory.** Names are matched against a strict
  pattern and resolved inside the backup directory only.
"""

from __future__ import annotations

import re
import shutil
import sqlite3
from datetime import datetime, timezone as datetime_timezone
from io import StringIO
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.management import call_command
from django.db import connection, connections
from django.utils import timezone

BACKUP_SUFFIX = ".sqlite3"

#: Only these names are ever accepted, so a request can never traverse the disk.
NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.sqlite3$")

#: Tables every valid backup of this project must contain.
REQUIRED_TABLES = {
    "django_migrations",
    "auth_user",
    "academics_course",
    "planner_studysession",
    "journal_activity",
}

#: Apps excluded from the JSON data export (framework bookkeeping, not user data).
EXPORT_EXCLUDE = [
    "contenttypes",
    "auth.permission",
    "sessions",
    "admin.logentry",
]


class BackupError(Exception):
    """Raised when a backup or restore cannot be completed safely."""


# ---------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------


def backup_dir() -> Path:
    """Return the directory that holds backups (created on demand)."""

    return Path(getattr(settings, "BACKUP_DIR", settings.BASE_DIR / "backups"))


def live_database_path() -> Path:
    """Return the on-disk path of the live database.

    ``BACKUP_DATABASE_PATH`` overrides the real database path; it exists so the
    restore flow can be exercised in tests without touching a running database.
    """

    override = getattr(settings, "BACKUP_DATABASE_PATH", None)
    if override:
        return Path(override)

    name = settings.DATABASES["default"]["NAME"]
    text = str(name)
    if text == ":memory:" or text.startswith("file:"):
        raise BackupError(
            "The live database is not a file on disk, so it cannot be restored."
        )
    return Path(name)


def _describe(path: Path) -> dict:
    stat = path.stat()
    size = stat.st_size
    return {
        "name": path.name,
        "path": str(path),
        "size_bytes": size,
        "size_label": _human_size(size),
        "modified": timezone.localtime(
            datetime.fromtimestamp(stat.st_mtime, tz=datetime_timezone.utc)
        ),
    }


def _human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


# ---------------------------------------------------------------------------
# Create, list, delete
# ---------------------------------------------------------------------------


def backup_database(prefix: str = "academic-hub") -> dict:
    """Take a consistent snapshot of the live database.

    The copy is made through SQLite's online backup API against the connection
    Django is already using, so it is safe while the server is running.
    """

    if connection.vendor != "sqlite":
        raise BackupError("Only SQLite databases can be backed up by this build.")

    directory = backup_dir()
    directory.mkdir(parents=True, exist_ok=True)

    stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
    safe_prefix = re.sub(r"[^A-Za-z0-9._-]", "-", prefix) or "academic-hub"
    target = directory / f"{safe_prefix}-{stamp}{BACKUP_SUFFIX}"
    if target.exists():
        target = directory / f"{safe_prefix}-{stamp}-{uuid4().hex[:6]}{BACKUP_SUFFIX}"

    connection.ensure_connection()
    source = connection.connection
    if source is None:
        raise BackupError("Could not open a database connection to back up.")

    destination = sqlite3.connect(str(target))
    try:
        source.backup(destination)
    except sqlite3.Error as exc:  # pragma: no cover - defensive
        destination.close()
        target.unlink(missing_ok=True)
        raise BackupError(f"The database backup failed: {exc}") from exc
    else:
        destination.close()

    return _describe(target)


def list_backups() -> list[dict]:
    """Return every backup, newest first."""

    directory = backup_dir()
    if not directory.exists():
        return []
    rows = [
        _describe(path)
        for path in directory.glob(f"*{BACKUP_SUFFIX}")
        if path.is_file()
    ]
    return sorted(rows, key=lambda row: row["modified"], reverse=True)


def resolve_backup(name: str) -> Path:
    """Return the path of a named backup, or raise :class:`BackupError`.

    The name is validated against a strict pattern and resolved inside the
    backup directory, so a crafted name can never reach another file.
    """

    if not name or not NAME_PATTERN.match(name):
        raise BackupError("That is not a valid backup name.")

    directory = backup_dir().resolve()
    candidate = (directory / name).resolve()
    if candidate.parent != directory:
        raise BackupError("That backup is outside the backup directory.")
    if not candidate.is_file():
        raise BackupError("That backup no longer exists.")
    return candidate


def delete_backup(name: str) -> str:
    """Delete a named backup and return its name."""

    path = resolve_backup(name)
    path.unlink()
    return name


# ---------------------------------------------------------------------------
# Validate and restore
# ---------------------------------------------------------------------------


def validate_backup(path: Path) -> None:
    """Confirm a candidate is a healthy SQLite database of this project."""

    try:
        probe = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise BackupError(f"The backup could not be opened: {exc}") from exc

    try:
        integrity = probe.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise BackupError("The backup failed SQLite's integrity check.")
        tables = {
            row[0]
            for row in probe.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    except sqlite3.DatabaseError as exc:
        raise BackupError(f"The backup is not a readable database: {exc}") from exc
    finally:
        probe.close()

    missing = REQUIRED_TABLES - tables
    if missing:
        raise BackupError(
            "The backup is missing expected tables "
            f"({', '.join(sorted(missing))}), so it is not a workspace backup."
        )


def restore_database(name: str, *, safety: bool = True) -> dict:
    """Replace the live database with a named backup.

    A safety backup of the current database is written first. If anything goes
    wrong while copying, the safety backup is restored so the workspace is left
    as it was.
    """

    source = resolve_backup(name)
    validate_backup(source)
    destination = live_database_path()

    safety_row = None
    if safety:
        safety_row = backup_database(prefix="pre-restore")

    # Close the live connection only when we are genuinely replacing the file
    # Django is using; a test override points somewhere else.
    replacing_live = Path(destination) == Path(settings.DATABASES["default"]["NAME"])
    if replacing_live:
        connections.close_all()

    try:
        shutil.copy2(source, destination)
    except OSError as exc:
        if safety_row:
            shutil.copy2(Path(safety_row["path"]), destination)
        raise BackupError(
            f"The restore failed and was rolled back: {exc}"
        ) from exc

    return {
        "restored": name,
        "safety_backup": safety_row["name"] if safety_row else None,
        "restart_recommended": replacing_live,
    }


# ---------------------------------------------------------------------------
# Data export
# ---------------------------------------------------------------------------


def export_data() -> tuple[str, str]:
    """Serialise the whole database to indented JSON.

    Returns ``(text, filename)``. Framework bookkeeping (content types,
    permissions, sessions and admin log entries) is excluded; user data is not.
    """

    stream = StringIO()
    call_command(
        "dumpdata",
        indent=2,
        exclude=EXPORT_EXCLUDE,
        stdout=stream,
    )
    text = stream.getvalue() or "[]"
    stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
    return text, f"academic-hub-export-{stamp}.json"
