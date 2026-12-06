"""Tests for Excel parsing, validation, preview and commit behaviour."""

import io
from datetime import time

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from openpyxl import load_workbook

from academics.importers import (
    ImportCommitError,
    ImportPreview,
    ImportRow,
    apply_import,
    build_sample_workbook,
    parse_course_code,
    parse_day,
    parse_time_range,
    parse_timetable_workbook,
    rows_from_payload,
)
from academics.models import Course, TimetableSession, Venue
from academics.tests.helpers import XLSX_CONTENT_TYPE, uploaded


class ParserTests(TestCase):
    def test_parse_course_code_uppercases_and_strips(self):
        self.assertEqual(parse_course_code(" ee321 "), "EE321")

    def test_parse_course_code_rejects_symbols(self):
        with self.assertRaises(ValueError):
            parse_course_code("EE 321!")

    def test_parse_day_accepts_weekday_names_and_abbreviations(self):
        self.assertEqual(parse_day("Monday"), 0)
        self.assertEqual(parse_day("mon"), 0)
        self.assertEqual(parse_day("Friday"), 4)

    def test_parse_day_rejects_weekends_with_a_clear_message(self):
        with self.assertRaisesMessage(ValueError, "Saturday and Sunday are not supported"):
            parse_day("Saturday")

    def test_parse_day_rejects_unknown_values(self):
        with self.assertRaisesMessage(ValueError, "weekday from Monday to Friday"):
            parse_day("Funday")

    def test_parse_time_range_returns_start_and_end(self):
        start, end = parse_time_range("08:00-10:00")

        self.assertEqual(start, time(8, 0))
        self.assertEqual(end, time(10, 0))

    def test_parse_time_range_preserves_seconds(self):
        start, end = parse_time_range("08:00:30-10:15:45")

        self.assertEqual(start, time(8, 0, 30))
        self.assertEqual(end, time(10, 15, 45))

    def test_parse_time_range_rejects_12_hour_format(self):
        with self.assertRaisesMessage(ValueError, "24-hour range"):
            parse_time_range("8am-10am")

    def test_parse_time_range_rejects_reversed_times(self):
        with self.assertRaisesMessage(ValueError, "end time must be after"):
            parse_time_range("10:00-08:00")

    def test_parse_time_range_rejects_times_outside_the_grid(self):
        with self.assertRaisesMessage(ValueError, "07:00 to 20:00"):
            parse_time_range("06:00-08:00")
        with self.assertRaisesMessage(ValueError, "07:00 to 20:00"):
            parse_time_range("19:00-21:00")


class WorkbookValidationTests(TestCase):
    def test_valid_workbook_is_parsed(self):
        preview = parse_timetable_workbook(
            uploaded(
                [
                    ("EE321", "Monday", "Room 204", "08:00-10:00"),
                    ("EE311", "Tuesday", "Lab 2", "10:00-12:00"),
                ]
            )
        )

        self.assertTrue(preview.is_valid)
        self.assertEqual(preview.row_count, 2)
        self.assertEqual(preview.total_hours, 4)
        self.assertEqual(preview.new_courses, ["EE311", "EE321"])
        self.assertEqual(preview.new_venues, ["Lab 2", "Room 204"])
        first = preview.rows[0]
        self.assertEqual(first.day, 0)
        self.assertEqual(first.day_label, "Monday")
        self.assertEqual(first.time_label, "08:00–10:00")

    def test_non_xlsx_file_is_rejected(self):
        upload = SimpleUploadedFile("timetable.csv", b"course_code,day", "text/csv")

        preview = parse_timetable_workbook(upload)

        self.assertFalse(preview.is_valid)
        self.assertIn("Only .xlsx workbooks are supported", preview.errors[0])

    def test_corrupt_xlsx_file_is_rejected(self):
        upload = SimpleUploadedFile("timetable.xlsx", b"not-a-zip", XLSX_CONTENT_TYPE)

        preview = parse_timetable_workbook(upload)

        self.assertFalse(preview.is_valid)
        self.assertIn("not a readable .xlsx workbook", preview.errors[0])

    def test_missing_columns_are_reported(self):
        preview = parse_timetable_workbook(
            uploaded(
                [("EE321", "Monday", "Room 204")],
                headers=("course_code", "day", "venue"),
            )
        )

        self.assertFalse(preview.is_valid)
        self.assertIn("Missing required column: time", preview.errors[0])

    def test_invalid_weekday_is_reported_with_the_row_number(self):
        preview = parse_timetable_workbook(
            uploaded([("EE321", "Saturday", "Room 204", "08:00-10:00")])
        )

        self.assertFalse(preview.is_valid)
        self.assertIn("Row 2", preview.errors[0])
        self.assertIn("Saturday and Sunday are not supported", preview.errors[0])

    def test_invalid_time_is_reported(self):
        preview = parse_timetable_workbook(
            uploaded([("EE321", "Monday", "Room 204", "8am-10am")])
        )

        self.assertFalse(preview.is_valid)
        self.assertIn("24-hour range", preview.errors[0])

    def test_overlap_inside_the_workbook_is_a_warning_and_rows_remain_valid(self):
        preview = parse_timetable_workbook(
            uploaded(
                [
                    ("EE321", "Monday", "Room 204", "08:00-10:00"),
                    ("EE311", "Monday", "Room 204", "09:00-11:00"),
                ]
            )
        )

        self.assertTrue(preview.is_valid)
        self.assertEqual(preview.row_count, 2)
        self.assertFalse(preview.errors)
        self.assertTrue(any("Row 2" in collision and "EE321" in collision for collision in preview.collisions))
        self.assertTrue(any("Row 3" in collision and "EE311" in collision for collision in preview.collisions))

    def test_duplicate_rows_inside_the_workbook_remain_valid_and_are_warned(self):
        preview = parse_timetable_workbook(
            uploaded(
                [
                    ("EE321", "Monday", "Room 204", "08:00-10:00"),
                    ("EE321", "Monday", "Room 204", "08:00-10:00"),
                ]
            )
        )

        self.assertTrue(preview.is_valid)
        self.assertEqual(preview.row_count, 2)
        self.assertTrue(any("exact duplicates" in collision for collision in preview.collisions))

    def test_blank_rows_are_ignored(self):
        preview = parse_timetable_workbook(
            uploaded(
                [
                    ("EE321", "Monday", "Room 204", "08:00-10:00"),
                    (None, None, None, None),
                ]
            )
        )

        self.assertTrue(preview.is_valid)
        self.assertEqual(preview.row_count, 1)

    def test_unrecognised_columns_produce_a_warning(self):
        preview = parse_timetable_workbook(
            uploaded(
                [("EE321", "Monday", "Room 204", "08:00-10:00", "extra")],
                headers=("course_code", "day", "venue", "time", "lecturer"),
            )
        )

        self.assertTrue(preview.is_valid)
        self.assertTrue(any("Ignored unrecognised column" in warning for warning in preview.warnings))

    def test_existing_duplicate_is_counted_and_warned(self):
        course = Course.objects.create(code="EE321", name="Electrical Machines II")
        venue = Venue.objects.create(name="Room 204")
        TimetableSession.objects.create(
            course=course,
            venue=venue,
            day=0,
            start_time=time(8, 0),
            end_time=time(10, 0),
        )

        preview = parse_timetable_workbook(
            uploaded([("EE321", "Monday", "Room 204", "08:00-10:00")])
        )

        self.assertTrue(preview.is_valid)
        self.assertEqual(preview.duplicate_count, 1)
        self.assertEqual(preview.new_courses, [])
        self.assertEqual(preview.new_venues, [])

    def test_clash_with_an_existing_lecture_is_warned(self):
        course = Course.objects.create(code="EE321", name="Electrical Machines II")
        venue = Venue.objects.create(name="Room 204")
        TimetableSession.objects.create(
            course=course,
            venue=venue,
            day=0,
            start_time=time(8, 0),
            end_time=time(10, 0),
        )

        preview = parse_timetable_workbook(
            uploaded([("EE311", "Monday", "Lab 2", "09:00-11:00")])
        )

        self.assertTrue(preview.is_valid)
        self.assertIn("EE321", " ".join(preview.collisions))
        self.assertTrue(any("overlaps existing session" in collision for collision in preview.collisions))
        self.assertIn("EE311", preview.new_courses)

    def test_payload_round_trip(self):
        preview = parse_timetable_workbook(
            uploaded([("EE321", "Monday", "Room 204", "08:00-10:00")])
        )

        rows = rows_from_payload(preview.to_payload())

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].course_code, "EE321")
        self.assertEqual(rows[0].start_time, time(8, 0))
        self.assertEqual(rows[0].end_time, time(10, 0))
        self.assertEqual(rows[0].day, 0)

    def test_payload_round_trip_preserves_seconds(self):
        preview = parse_timetable_workbook(
            uploaded([("EE321", "Monday", "Room 204", "08:00:30-10:00:45")])
        )

        rows = rows_from_payload(preview.to_payload())

        self.assertEqual(rows[0].start_time, time(8, 0, 30))
        self.assertEqual(rows[0].end_time, time(10, 0, 45))


class ApplyImportTests(TestCase):
    def make_rows(self):
        return [
            ImportRow(
                row_number=2,
                course_code="EE321",
                day=0,
                venue="Room 204",
                start_time=time(8, 0),
                end_time=time(10, 0),
            ),
            ImportRow(
                row_number=3,
                course_code="EE311",
                day=2,
                venue="Lab 2",
                start_time=time(14, 0),
                end_time=time(16, 0),
            ),
        ]

    def test_merge_creates_courses_venues_and_sessions(self):
        result = apply_import(self.make_rows(), mode="merge")

        self.assertEqual(result, {"created": 2, "skipped": 0})
        self.assertEqual(Course.objects.count(), 2)
        self.assertEqual(Venue.objects.count(), 2)
        self.assertEqual(TimetableSession.objects.count(), 2)
        self.assertTrue(Course.objects.filter(code="EE321", name="EE321").exists())

    def test_merge_preserves_rows_that_match_existing_sessions(self):
        apply_import(self.make_rows(), mode="merge")

        result = apply_import(self.make_rows(), mode="merge")

        self.assertEqual(result, {"created": 2, "skipped": 0})
        self.assertEqual(TimetableSession.objects.count(), 4)

    def test_replace_requires_acknowledgement(self):
        apply_import(self.make_rows(), mode="merge")

        with self.assertRaises(ImportCommitError):
            apply_import(self.make_rows(), mode="replace")

        self.assertEqual(TimetableSession.objects.count(), 2)

    def test_replace_deletes_existing_sessions_first(self):
        apply_import(self.make_rows(), mode="merge")
        replacement = [
            ImportRow(
                row_number=2,
                course_code="EE341",
                day=4,
                venue="Room 105",
                start_time=time(16, 0),
                end_time=time(18, 0),
            )
        ]

        result = apply_import(replacement, mode="replace", acknowledge_replace=True)

        self.assertEqual(result["created"], 1)
        self.assertEqual(TimetableSession.objects.count(), 1)
        self.assertEqual(TimetableSession.objects.get().course.code, "EE341")

    def test_overlapping_merge_preserves_existing_and_imported_sessions(self):
        course = Course.objects.create(code="EE321", name="Electrical Machines II")
        venue = Venue.objects.create(name="Room 204")
        TimetableSession.objects.create(
            course=course,
            venue=venue,
            day=0,
            start_time=time(8, 0),
            end_time=time(10, 0),
        )
        rows = [
            ImportRow(
                row_number=2,
                course_code="EE311",
                day=0,
                venue="Room 204",
                start_time=time(9, 0),
                end_time=time(11, 0),
            )
        ]

        result = apply_import(rows, mode="merge")

        self.assertEqual(result, {"created": 1, "skipped": 0})
        self.assertEqual(TimetableSession.objects.count(), 2)
        imported = TimetableSession.objects.get(course__code="EE311")
        self.assertEqual(imported.start_time, time(9, 0))
        self.assertEqual(imported.end_time, time(11, 0))
        self.assertEqual(imported.day, 0)
        self.assertEqual(imported.venue.name, "Room 204")

    def test_overlapping_rows_from_workbook_are_all_created(self):
        preview = parse_timetable_workbook(
            uploaded(
                [
                    ("EE321", "Monday", "Room 204", "08:00-10:00"),
                    ("EE311", "Monday", "Lab 2", "09:00-11:00"),
                ]
            )
        )

        result = apply_import(rows_from_payload(preview.to_payload()), mode="merge")

        sessions = list(
            TimetableSession.objects.select_related("course", "venue").order_by(
                "start_time"
            )
        )
        self.assertEqual(result, {"created": 2, "skipped": 0})
        self.assertEqual(len(sessions), 2)
        self.assertEqual(
            [
                (
                    session.course.code,
                    session.venue.name,
                    session.day,
                    session.start_time,
                    session.end_time,
                )
                for session in sessions
            ],
            [
                ("EE321", "Room 204", 0, time(8, 0), time(10, 0)),
                ("EE311", "Lab 2", 0, time(9, 0), time(11, 0)),
            ],
        )

    def test_import_preserves_second_precision_in_times(self):
        preview = parse_timetable_workbook(
            uploaded([("EE321", "Monday", "Room 204", "08:00:30-10:00:45")])
        )

        apply_import(rows_from_payload(preview.to_payload()), mode="merge")

        session = TimetableSession.objects.get()
        self.assertEqual(session.start_time, time(8, 0, 30))
        self.assertEqual(session.end_time, time(10, 0, 45))

    def test_empty_rows_are_rejected(self):
        with self.assertRaises(ImportCommitError):
            apply_import([], mode="merge")

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ImportCommitError):
            apply_import(self.make_rows(), mode="sideways")


class SampleWorkbookTests(TestCase):
    def test_sample_workbook_uses_the_required_headers(self):
        content = build_sample_workbook()

        workbook = load_workbook(io.BytesIO(content))
        worksheet = workbook.active
        headers = [cell.value for cell in worksheet[1]]

        self.assertEqual(headers, ["course_code", "day", "venue", "time"])
        self.assertEqual(worksheet.max_row, 6)
        workbook.close()

    def test_empty_preview_is_invalid(self):
        preview = ImportPreview(filename="empty.xlsx")

        self.assertFalse(preview.is_valid)
