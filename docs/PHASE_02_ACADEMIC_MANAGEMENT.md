# Phase 2 — Academic Management: implementation record

- **Date completed:** 15 November 2026
- **Environment:** Windows, Python 3.15.2, Django 6.1.3, SQLite
- **Status:** Complete — awaiting approval before Phase 3

---

## 1. Inputs and scope

The Phase 2 brief asked for academic data management, an Excel `.xlsx` timetable
importer with preview and explicit confirmation, a responsive weekly timetable,
calendar events, dashboard integration, tests and documentation.

> **Note on project documents:** `MASTER_PROJECT_CONTEXT.md` and
> `prompts/PHASE_02_ACADEMIC_MANAGEMENT.md` were requested before coding, but
> neither file exists in the project. Phase 2 was therefore implemented from the
> Phase 2 brief supplied in the conversation. Both files should be restored
> before Phase 3 so future work can be checked against them.

Only Phase 2 was implemented. No planner, notebook, capture, task, analytics or
settings functionality was added.

### Compatibility

The project remains on Django 6.1.3 and Python 3.15.2. Phase 2 adds a single new
dependency, `openpyxl==3.1.5`, pinned in `requirements.txt` and installed in
`.venv`.

---

## 2. What was delivered

### Academic app

A new `academics` app owns all academic data and views. Phase 1 apps and their
migrations were left untouched; Phase 1 data is preserved.

| Area | Delivered |
| ---- | --------- |
| Models | `Lecturer`, `Venue`, `Course`, `TimetableSession`, `AcademicEvent` |
| Migration | `academics/0001_initial.py` |
| Timetable | Monday–Friday weekly grid, 07:00–20:00, hourly lines |
| Import | `.xlsx` upload, validation, preview, merge/replace confirmation |
| Sample file | `/timetable/sample.xlsx` download |
| Manual entry | Session add, edit and delete with confirmation |
| Academic records | Full CRUD for courses, lecturers and venues |
| Calendar | Month grid, type filter, upcoming events, event CRUD |
| Dashboard | Live lectures, hours, deadlines, courses and checklist |

### Navigation

`dashboard/navigation.py` now supports `active_prefixes`, so related academic
pages keep the correct sidebar item highlighted. Timetable and Calendar are
`available=True`; the remaining six destinations stay clearly labelled "Soon".

| Order | Label | Phase 2 state |
| ----- | ----- | ------------- |
| 1 | Dashboard | Live |
| 2 | My Timetable | Live |
| 3 | Academic Calendar | Live |
| 4 | Study Planner | Coming soon |
| 5 | CR Notebook | Coming soon |
| 6 | Quick Capture | Coming soon |
| 7 | Tasks and Projects | Coming soon |
| 8 | Analytics | Coming soon |
| 9 | Settings | Coming soon |

---

## 3. Data model

### `Lecturer`

Name (required), email, department and phone. Names are trimmed and checked for
case-insensitive duplicates.

### `Venue`

Unique name, optional building and capacity. Venues are `PROTECT`ed by timetable
sessions, so an in-use venue cannot be deleted.

### `Course`

Unique code (2–20 characters, starts with a letter, saved in capitals), name,
credits, optional lecturer, description and an auto-assigned colour from a
ten-colour palette. Deleting a course with sessions is blocked; `colour_tint`
supplies the translucent block background.

### `TimetableSession`

One weekly lecture: course, venue, day (`0` = Monday … `4` = Friday), start and
end time, optional notes. It stores the weekday as an integer rather than a
display string so a future planner or notification job can query it directly.
Validation/constraints enforce:

- Monday–Friday only;
- end time after start time;
- sessions inside the 07:00–20:00 teaching window;
- no overlap with another session on the same day.

### `AcademicEvent`

Dated commitment with a type (`CAT`, `Test`, `Assignment`, `Examination`,
`Deadline`, `Other`), optional course, optional start/end time, location and
notes. An end time requires a start time and must be later than it.

### Design decisions

- All academic data is workspace-wide, matching the single local student
  account. There is no per-user ownership yet.
- Overlaps are rejected by forms, models and the importer. The renderer still
  supports overlap lanes defensively for data created through admin or bulk
  tooling.
- Course colours are assigned deterministically from the palette the first time
  a course is saved.

---

## 4. Excel import

### Expected format

The first sheet must contain the headers `course_code`, `day`, `venue`, `time`
in any order. Example row: `EE321 | Monday | Room 204 | 08:00-10:00`.

### Parsing rules

- Only `.xlsx` files are accepted; files up to 5 MB and 500 session rows.
- Headers tolerate case, spaces and hyphens (`Course Code` → `course_code`).
  Unrecognised columns are reported as warnings and ignored.
- Weekday names and common abbreviations (`Mon`, `Tues`, `Thurs`) are accepted.
  Saturdays and Sundays are rejected with a clear message.
- Times must use a 24-hour range (`08:00-10:00`, also accepting `–`, `—` or
  `to`) and fit inside 07:00–20:00.
- Course codes normalise to capitals; venues collapse repeated whitespace.
- Blank rows are ignored.

### Validation and preview

Every problem is reported with its row number. The importer reports:

- **Blocking errors:** missing required columns, invalid course codes, weekdays,
  venues and time ranges.
- **Warnings:** duplicate or overlapping rows inside the workbook, exact
  matches already in the timetable, and clashes with existing sessions.

The preview lists every valid row, total hours, new courses and venues that will
be created, warnings with the affected rows and activities, and blocking errors.
Overlaps never prevent a valid row from being imported. **Nothing is written during preview.**
The validated payload is stored in the user's session; a fresh upload replaces
any pending preview and the pending preview can be cancelled.

### Confirmation

Saving requires a separate POST from the preview page:

- **Merge** — keep existing sessions and add every valid workbook row, including overlaps.
- **Replace** — delete every existing session first. The UI requires the
  replace radio plus a confirmation checkbox; the server checks the
  acknowledgement again.

Imports run inside a transaction. If any row fails model validation, every
change is rolled back and the errors are shown instead of silently overwriting
the timetable. Missing courses are created with the code as a temporary name and
zero credits; missing venues are created by name.

---

## 5. Weekly timetable

The grid is computed in Python (`academics/grid.py`) rather than with JavaScript:

- five Monday–Friday columns and hourly lines from 07:00 to 20:00;
- 64 px per hour;
- each session is one continuous absolutely-positioned block for its full
  duration, so a 08:00–10:00 lecture is a single two-hour block;
- short sessions keep a readable minimum height;
- overlapping sessions are grouped into clusters and assigned lanes, then shown
  side by side instead of hiding one another;
- today's column is highlighted and a live session is marked during teaching
  hours;
- course code, name, venue and time appear when the block is tall enough, with
  container queries hiding details in short or narrow blocks.

The page includes an Import Excel button, manual entry, a sample download, a
course filter and a "Clear filter" link. On small screens the grid scrolls
horizontally with a sticky time gutter. The course filter auto-submits only as a
progressive enhancement; the Filter button works without JavaScript.

---

## 6. Calendar

The calendar renders a month grid with Monday-first weeks, today highlighting,
month navigation and an event-type filter. Events display their title, course
code and time (or "All day"). A side panel lists the next six events. Event
create/edit/delete are available from the calendar, with delete confirmation.

---

## 7. Dashboard integration

The dashboard now uses live academic data:

- lectures today and the first start time;
- weekly scheduled hours;
- upcoming deadlines within 14 days;
- active course count and courses with lecturers;
- the next four lectures across today and the coming week;
- upcoming deadlines with course and date;
- a Phase 2 setup checklist (sign-in, shell, timetable, course/lecturer,
  calendar dates);
- the six remaining coming-soon modules.

Empty states link directly to the importer or the relevant add form.

---

## 8. Test coverage

Command:

```powershell
.\.venv\Scripts\python.exe manage.py test
```

Result: **130 tests — OK**, 1 skipped. The skipped test only runs when the
current day is a weekday.

| Area | Coverage |
| ---- | -------- |
| Models | Code normalisation, colours, venue labels, time windows, weekends, overlap rejection, event time rules |
| Import parsing | Code/day/time parsing, 12-hour rejection, reversed/out-of-window times, weekend messages |
| Workbook validation | Valid files, non-`.xlsx`, corrupt files, missing columns, invalid rows, duplicates, workbook and existing-session clashes, warnings, payload round-trip |
| Import commit | Merge, duplicate skipping, replace acknowledgement, replace deletion, rollback on overlap, invalid mode/empty rows |
| Grid | Five columns, 14 hour slots, 832 px height, multi-hour block geometry, minimum height, overlap lanes, sequential sessions, today marking, week dates |
| Timetable views | Empty state, full grid rendering, course filter, sample download |
| Import views | Upload validation, preview without saving, merge/replace confirmation, missing mode, invalid workbook, cancel, no pending upload |
| CRUD | Session create/edit/delete, overlap rejection, course search/create/edit/delete protection, lecturer and venue CRUD, in-use protection |
| Calendar | Month rendering, event display, type filter, create/edit/delete |
| Dashboard | Upcoming lecture and deadline, today's count, empty-state import link |
| Phase 1 regression | Authentication, navigation, placeholders and configuration still pass |

Two defects found during the first full run were fixed:

1. `parse_timetable_workbook` validated rows into a local list but never assigned
   it to `preview.rows`, producing an empty preview with no errors. The preview
   now exposes the validated rows.
2. Event create/edit redirected with an f-string view name containing a query
   string, which Django treated as a URL name. Both views now reverse the
   calendar URL and append `?month=…`.

---

## 9. Verification performed

```text
python manage.py check
→ System check identified no issues (0 silenced).

python manage.py makemigrations --check --dry-run
→ No changes detected

python manage.py migrate
→ No migrations to apply (academics.0001_initial already applied)

python manage.py test
→ Ran 130 tests — OK (skipped=1)

python manage.py collectstatic --noinput
→ 134 static files copied to staticfiles/

python manage.py runserver 127.0.0.1:8000
→ server started on port 8000
```

Live smoke checks with the local `admin` account:

- `/`, `/timetable/`, `/calendar/`, `/courses/`, `/lecturers/`, `/venues/`,
  `/timetable/import/` and `/calendar/add/` all return 200.
- `/timetable/add/` correctly redirects when no course or venue exists.
- The generated sample workbook parses as valid with 5 rows and no warnings.
- Uploading the sample redirects to `/timetable/import/preview/`, which renders
  `EE321` and "Review before you save".
- Cancelling the preview clears it and leaves the timetable unchanged.

---

## 10. Known limitations

- Data is shared across the workspace; there is no per-user separation.
- Imports create placeholder course names and zero credits until edited.
- Replacement imports delete all existing sessions, including manually entered
  ones. This is intentional but must be confirmed explicitly.
- No recurring events, reminders, notifications or calendar sync.
- The weekly grid is a fixed 07:00–20:00 window; sessions outside it are rejected.
- Overlapping sessions are prevented in normal flows and rendered side by side
  only for legacy/admin-created data.
- The master context and Phase 2 prompt were unavailable, as noted in section 1.

---

## 11. Ready for Phase 3 when approved

1. Restore `MASTER_PROJECT_CONTEXT.md` and the Phase 3 prompt if they exist.
2. Confirm whether the study planner should read `TimetableSession` directly or
   introduce a separate study-block model.
3. Confirm the notification approach before adding reminder fields.
4. Decide whether data should stay workspace-wide or become per-user before the
   planner stores larger volumes of personal data.
5. Change the local `admin` password or remove the demo account if it is not
   wanted.
