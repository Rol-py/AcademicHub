"""Excel timetable import: validation, preview and persistence.

Only ``.xlsx`` workbooks are accepted. The required header row is::

    course_code | day | venue | time

Rows are never written during preview. A validated preview is stored in the
user's session and committed only after an explicit confirmation.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import time

from django.core.exceptions import ValidationError
from django.db import transaction
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils.exceptions import InvalidFileException

from .models import (
    GRID_END,
    GRID_START,
    WEEKDAYS,
    Course,
    TimetableSession,
    Venue,
)

MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_IMPORT_ROWS = 500

REQUIRED_COLUMNS = ("course_code", "day", "venue", "time")

TIME_RANGE_RE = re.compile(
    r"^(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(?:-|–|—|to)\s*"
    r"(\d{1,2}):(\d{2})(?::(\d{2}))?$",
    re.IGNORECASE,
)
COURSE_CODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{1,19}$")

DAY_ALIASES = {
    "mon": "monday",
    "tue": "tuesday",
    "tues": "tuesday",
    "wed": "wednesday",
    "thu": "thursday",
    "thur": "thursday",
    "thurs": "thursday",
    "fri": "friday",
}

SAMPLE_ROWS = (
    ("EE321", "Monday", "Room 204", "08:00-10:00"),
    ("EE311", "Tuesday", "Lab 2", "10:00-12:00"),
    ("EE341", "Wednesday", "Room 105", "14:00-16:00"),
    ("EE321", "Thursday", "Room 204", "08:00-10:00"),
    ("EE351", "Friday", "Lab 2", "16:00-18:00"),
)


class WorkbookError(Exception):
    """Raised when the uploaded file cannot be read at all."""


class ImportCommitError(Exception):
    """Raised when a confirmed import cannot be saved."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


@dataclass(frozen=True)
class ImportRow:
    """A validated spreadsheet row, ready for persistence."""

    row_number: int
    course_code: str
    day: int
    venue: str
    start_time: time
    end_time: time

    @property
    def day_label(self) -> str:
        return _day_label(self.day)

    @property
    def time_label(self) -> str:
        time_format = (
            "%H:%M:%S"
            if self.start_time.second or self.end_time.second
            else "%H:%M"
        )
        return f"{self.start_time:{time_format}}–{self.end_time:{time_format}}"

    @property
    def duration_minutes(self) -> float:
        start = (
            self.start_time.hour * 3600
            + self.start_time.minute * 60
            + self.start_time.second
            + self.start_time.microsecond / 1_000_000
        )
        end = (
            self.end_time.hour * 3600
            + self.end_time.minute * 60
            + self.end_time.second
            + self.end_time.microsecond / 1_000_000
        )
        return max(end - start, 0) / 60

    @property
    def key(self) -> tuple:
        return (
            self.course_code.upper(),
            self.day,
            self.venue.casefold(),
            self.start_time,
            self.end_time,
        )


def _day_label(value: int) -> str:
    from .models import DAY_CHOICES

    return dict(DAY_CHOICES).get(value, "")


@dataclass
class ImportPreview:
    """Everything the preview page needs, and nothing that is saved yet."""

    filename: str
    rows: list[ImportRow] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    collisions: list[str] = field(default_factory=list)
    new_courses: list[str] = field(default_factory=list)
    new_venues: list[str] = field(default_factory=list)
    duplicate_count: int = 0

    @property
    def is_valid(self) -> bool:
        return not self.errors and bool(self.rows)

    @property
    def total_hours(self) -> float:
        return sum(row.duration_minutes for row in self.rows) / 60

    @property
    def row_count(self) -> int:
        return len(self.rows)

    def to_payload(self) -> dict:
        return {
            "filename": self.filename,
            "rows": [
                {
                    "row_number": row.row_number,
                    "course_code": row.course_code,
                    "day": row.day,
                    "day_label": _day_label(row.day),
                    "venue": row.venue,
                    "start_time": row.start_time.isoformat(timespec="seconds"),
                    "end_time": row.end_time.isoformat(timespec="seconds"),
                    "time_label": row.time_label,
                    "duration_hours": row.duration_minutes / 60,
                }
                for row in self.rows
            ],
            "errors": self.errors,
            "warnings": self.warnings,
            "collisions": self.collisions,
            "new_courses": self.new_courses,
            "new_venues": self.new_venues,
            "duplicate_count": self.duplicate_count,
            "total_hours": self.total_hours,
        }


def rows_from_payload(payload: dict) -> list[ImportRow]:
    """Rebuild validated rows from the session payload."""
    rows = []
    for item in payload.get("rows", []):
        rows.append(
            ImportRow(
                row_number=int(item["row_number"]),
                course_code=str(item["course_code"]),
                day=int(item["day"]),
                venue=str(item["venue"]),
                start_time=time.fromisoformat(item["start_time"]),
                end_time=time.fromisoformat(item["end_time"]),
            )
        )
    return rows


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def parse_day(value) -> int:
    key = _text(value).strip().lower()
    if key in DAY_ALIASES:
        key = DAY_ALIASES[key]
    if key not in WEEKDAYS:
        if key in {"saturday", "sunday", "sat", "sun"}:
            raise ValueError(
                "Saturday and Sunday are not supported. Use Monday to Friday."
            )
        raise ValueError(
            "Use a weekday from Monday to Friday (for example, Monday)."
        )
    return WEEKDAYS[key]


def parse_time_range(value) -> tuple[time, time]:
    raw = _text(value)
    match = TIME_RANGE_RE.match(raw)
    if not match:
        raise ValueError("Time must be a 24-hour range such as 08:00-10:00.")

    (
        start_hour,
        start_minute,
        start_second,
        end_hour,
        end_minute,
        end_second,
    ) = (int(part or 0) for part in match.groups())
    if (
        start_hour > 23
        or end_hour > 23
        or start_minute > 59
        or end_minute > 59
        or start_second > 59
        or end_second > 59
    ):
        raise ValueError(
            "Time must use 24-hour hours (00–23), minutes and seconds (00–59)."
        )

    start = time(start_hour, start_minute, start_second)
    end = time(end_hour, end_minute, end_second)
    if end <= start:
        raise ValueError("The end time must be after the start time.")
    if start < GRID_START or end > GRID_END:
        raise ValueError(
            "Sessions must fit inside the timetable window, 07:00 to 20:00."
        )
    return start, end


def parse_course_code(value) -> str:
    code = _text(value).strip().upper()
    if not code:
        raise ValueError("Enter a course code.")
    if not COURSE_CODE_RE.match(code):
        raise ValueError(
            "Use 2–20 characters starting with a letter. Letters, numbers, "
            "hyphens and underscores are allowed."
        )
    return code


def parse_venue(value) -> str:
    venue = " ".join(_text(value).split())
    if not venue:
        raise ValueError("Enter a venue.")
    if len(venue) > 120:
        raise ValueError("Venue names must be 120 characters or fewer.")
    return venue


def _overlaps(left: ImportRow, right: ImportRow) -> bool:
    return (
        left.day == right.day
        and left.start_time < right.end_time
        and left.end_time > right.start_time
    )


def _read_rows(file) -> tuple[list[str], list[tuple[int, tuple]]]:
    """Return normalised headers and non-empty data rows."""

    try:
        workbook = load_workbook(file, read_only=True, data_only=True)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, OSError, ValueError) as exc:
        raise WorkbookError(
            "That file is not a readable .xlsx workbook. Re-save it in Excel and try again."
        ) from exc

    try:
        worksheet = workbook.active
        if worksheet is None:
            raise WorkbookError("The workbook does not contain a worksheet.")

        iterator = worksheet.iter_rows(values_only=True)
        header_row = None
        for _ in range(10):
            row = next(iterator, None)
            if row is None:
                break
            if any(_text(cell) for cell in row):
                header_row = row
                break
        if header_row is None:
            raise WorkbookError("The first sheet is empty.")

        headers = [
            _text(cell).lower().replace(" ", "_").replace("-", "_")
            for cell in header_row
        ]
        data_rows = []
        for row_number, row in enumerate(iterator, start=2):
            if not any(_text(cell) for cell in row):
                continue
            data_rows.append((row_number, tuple(row)))
            if len(data_rows) > MAX_IMPORT_ROWS:
                raise WorkbookError(
                    f"The workbook has too many rows. Import at most {MAX_IMPORT_ROWS} sessions at a time."
                )
        return headers, data_rows
    finally:
        workbook.close()


def parse_timetable_workbook(file) -> ImportPreview:
    """Parse, validate and compare an uploaded workbook without saving it."""

    filename = getattr(file, "name", "timetable.xlsx")
    preview = ImportPreview(filename=filename)

    if not filename.lower().endswith(".xlsx"):
        preview.errors.append("Only .xlsx workbooks are supported. Save the file as .xlsx.")
        return preview

    size = getattr(file, "size", None)
    if size is not None and size > MAX_IMPORT_BYTES:
        preview.errors.append("The workbook is larger than 5 MB. Import a smaller file.")
        return preview

    try:
        headers, data_rows = _read_rows(file)
    except WorkbookError as exc:
        preview.errors.append(str(exc))
        return preview

    missing = [column for column in REQUIRED_COLUMNS if column not in headers]
    if missing:
        preview.errors.append(
            "Missing required column"
            + ("s" if len(missing) > 1 else "")
            + ": "
            + ", ".join(missing)
            + ". The header row must contain course_code, day, venue and time."
        )
        return preview

    extras = [
        header
        for header in headers
        if header and header not in REQUIRED_COLUMNS
    ]
    if extras:
        preview.warnings.append(
            "Ignored unrecognised column"
            + ("s" if len(extras) > 1 else "")
            + ": "
            + ", ".join(sorted(set(extras)))
            + "."
        )

    if not data_rows:
        preview.errors.append("The workbook has a header row but no timetable rows.")
        return preview

    indexes = {column: headers.index(column) for column in REQUIRED_COLUMNS}
    rows: list[ImportRow] = []

    for row_number, values in data_rows:
        def cell(column: str):
            index = indexes[column]
            return values[index] if index < len(values) else None

        problems = []
        course_code = day = venue = None
        start = end = None

        try:
            course_code = parse_course_code(cell("course_code"))
        except ValueError as exc:
            problems.append(str(exc))

        try:
            day = parse_day(cell("day"))
        except ValueError as exc:
            problems.append(str(exc))

        try:
            venue = parse_venue(cell("venue"))
        except ValueError as exc:
            problems.append(str(exc))

        try:
            start, end = parse_time_range(cell("time"))
        except ValueError as exc:
            problems.append(str(exc))

        if problems:
            preview.errors.append(f"Row {row_number}: " + " ".join(problems))
            continue

        rows.append(
            ImportRow(
                row_number=row_number,
                course_code=course_code,
                day=day,
                venue=venue,
                start_time=start,
                end_time=end,
            )
        )

    preview.rows = rows

    # Collisions are informational; every valid workbook row remains importable.
    for first_index, first in enumerate(rows):
        for second in rows[first_index + 1 :]:
            if not _overlaps(first, second):
                continue
            description = (
                f"Row {first.row_number} ({first.course_code}, {first.venue}, "
                f"{first.day_label} {first.time_label}) overlaps Row "
                f"{second.row_number} ({second.course_code}, {second.venue}, "
                f"{second.day_label} {second.time_label}). Both rows will be imported."
            )
            if first.key == second.key:
                description += " The workbook rows are exact duplicates."
            preview.collisions.append(description)

    # Compare with what is already in the timetable.
    existing_codes = set(
        Course.objects.filter(code__in={row.course_code for row in rows}).values_list(
            "code", flat=True
        )
    )
    preview.new_courses = sorted({row.course_code for row in rows} - existing_codes)

    existing_venues = {
        name.casefold(): name
        for name in Venue.objects.filter(
            name__in={row.venue for row in rows}
        ).values_list("name", flat=True)
    }
    preview.new_venues = sorted(
        {row.venue for row in rows if row.venue.casefold() not in existing_venues}
    )

    for row in rows:
        duplicate = (
            TimetableSession.objects.filter(
                course__code__iexact=row.course_code,
                day=row.day,
                venue__name__iexact=row.venue,
                start_time=row.start_time,
                end_time=row.end_time,
            )
            .select_related("course", "venue")
            .first()
        )
        if duplicate:
            preview.duplicate_count += 1
            preview.collisions.append(
                f"Row {row.row_number} ({row.course_code}, {row.venue}, "
                f"{row.day_label} {row.time_label}) matches existing session "
                f"{duplicate.course.code} ({duplicate.venue.name}, "
                f"{duplicate.get_day_display()} {duplicate.time_label}). "
                "The imported row will still be added."
            )
            continue

        conflicts = (
            TimetableSession.objects.filter(
                day=row.day,
                start_time__lt=row.end_time,
                end_time__gt=row.start_time,
            )
            .select_related("course", "venue")
            .order_by("start_time")
        )
        for conflict in conflicts:
            preview.collisions.append(
                f"Row {row.row_number} ({row.course_code}, {row.venue}, "
                f"{row.day_label} {row.time_label}) overlaps existing session "
                f"{conflict.course.code} ({conflict.venue.name}, "
                f"{conflict.get_day_display()} {conflict.time_label}). "
                "The imported row will still be added."
            )

    return preview


def apply_import(
    rows: list[ImportRow], *, mode: str, acknowledge_replace: bool = False
) -> dict[str, int]:
    """Persist a confirmed import atomically.

    ``mode`` is ``"merge"`` (keep existing sessions and add every valid row) or
    ``"replace"`` (delete every existing timetable session first). Replace must
    be explicitly acknowledged by the caller.
    """

    if not rows:
        raise ImportCommitError(["There are no valid rows to import."])
    if mode not in {"merge", "replace"}:
        raise ImportCommitError(["Choose whether to merge or replace the timetable."])
    if mode == "replace" and not acknowledge_replace:
        raise ImportCommitError(
            ["Tick the confirmation box before replacing your existing timetable."]
        )

    created = 0
    skipped = 0
    errors: list[str] = []

    try:
        with transaction.atomic():
            if mode == "replace":
                TimetableSession.objects.all().delete()

            for row in rows:
                course = Course.objects.filter(code__iexact=row.course_code).first()
                if course is None:
                    course = Course(
                        code=row.course_code,
                        name=row.course_code,
                        credits=0,
                    )
                    try:
                        course.full_clean()
                    except ValidationError as exc:
                        errors.append(f"Row {row.row_number}: " + " ".join(exc.messages))
                        continue
                    course.save()

                venue = Venue.objects.filter(name__iexact=row.venue).first()
                if venue is None:
                    venue = Venue(name=row.venue)
                    try:
                        venue.full_clean()
                    except ValidationError as exc:
                        errors.append(f"Row {row.row_number}: " + " ".join(exc.messages))
                        continue
                    venue.save()

                session = TimetableSession(
                    course=course,
                    venue=venue,
                    day=row.day,
                    start_time=row.start_time,
                    end_time=row.end_time,
                )
                try:
                    session.full_clean(allow_overlaps=True)
                except ValidationError as exc:
                    errors.append(f"Row {row.row_number}: " + " ".join(exc.messages))
                    continue
                session.save()
                created += 1

            if errors:
                raise ImportCommitError(errors)
    except ImportCommitError:
        raise
    except Exception as exc:  # pragma: no cover - defensive database failure path
        raise ImportCommitError([f"Could not import the timetable: {exc}"]) from exc

    return {"created": created, "skipped": skipped}


def build_sample_workbook() -> bytes:
    """Return a styled .xlsx sample using the required header names."""

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Timetable"
    worksheet.append(list(REQUIRED_COLUMNS))
    for row in SAMPLE_ROWS:
        worksheet.append(list(row))

    header_fill = PatternFill("solid", fgColor="1F2A44")
    header_font = Font(bold=True, color="FFFFFF")
    for cell in worksheet[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left")

    widths = {"A": 16, "B": 14, "C": 18, "D": 16}
    for column, width in widths.items():
        worksheet.column_dimensions[column].width = width

    worksheet.freeze_panes = "A2"
    buffer = io.BytesIO()
    workbook.save(buffer)
    workbook.close()
    return buffer.getvalue()
