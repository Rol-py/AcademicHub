"""Shared helpers for the academic test suite."""

import io

from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

REQUIRED_HEADERS = ("course_code", "day", "venue", "time")


def workbook_bytes(rows, headers=REQUIRED_HEADERS):
    """Build an in-memory .xlsx file with the given header and data rows."""

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Timetable"
    worksheet.append(list(headers))
    for row in rows:
        worksheet.append(list(row))

    buffer = io.BytesIO()
    workbook.save(buffer)
    workbook.close()
    return buffer.getvalue()


def uploaded(rows, name="timetable.xlsx", headers=REQUIRED_HEADERS):
    """Return an uploaded .xlsx file for a Django form or view."""

    return SimpleUploadedFile(
        name,
        workbook_bytes(rows, headers=headers),
        content_type=XLSX_CONTENT_TYPE,
    )
