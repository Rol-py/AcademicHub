# Phase 6 — Analytics, Daily Review, Backup and Global Search

Phase 6 is the final phase of the Academic Hub. It adds three things the earlier
phases deliberately left out — an analytics dashboard, an evening daily review,
and a backup/restore/export surface — and it adds global search across the whole
workspace. It also closes out the project with quality hardening, error pages and
final documentation.

The phase builds on the Phase 1 workspace, the Phase 2 timetable and calendar, the
Phase 3 study planner, the Phase 4 journal and the Phase 5 notification system. It
**does not change any Phase 1–5 model**. Everything new lives in two new apps,
`analytics` and `backup`, plus a search module and view in `dashboard`.

The guiding rules are deliberately conservative:

1. **Time is not mastery.** Hours planned or completed describe time set aside,
   never how well a subject is understood. The analytics dashboard says so on every
   page.
2. **Only real signals are reported.** If the data does not record a completion,
   the dashboard does not invent one. It reports the item as upcoming or past
   instead.
3. **Nothing destructive without a safety net.** A restore writes a `pre-restore`
   backup first and rolls back to it if the copy fails.

---

## 1. Scope delivered

- A new `analytics` app with the analytics dashboard, the evening daily review and
  the review history, and one model (`DailyReview`).
- Daily, weekly and monthly summary windows covering study hours, planned versus
  completed sessions, missed activities, course workload, assignment completion,
  academic-calendar activity, CR responsibilities, group discussions, practical
  activities and personal-task progress.
- An evening review with six free-text prompts (planned, completed, missed,
  learned, improve, prioritise tomorrow), pre-filled with the day's timetable,
  planner, calendar and journal records.
- A new `backup` app (no models) providing database backup, restore and JSON data
  export, through both a web UI and management commands.
- Global search across courses, the timetable, the academic calendar, study
  sessions, the CR notebook, quick capture, tasks and the experience journal.
- Final quality work: custom 403/404/500 pages, security and access-control review,
  responsive and accessible layouts, and the closing documentation.

Out of scope: tasks/projects and settings functionality (still clearly labelled
placeholders), registration and password reset, per-user data ownership,
production deployment configuration and any change to Phase 1–5 behaviour.

---

## 2. Data model

`analytics/models.py` defines one model; the migration is
`analytics/0001_initial.py`. The `backup` app defines no models — it operates on
files only.

### `DailyReview`

One evening review for one user on one day.

| Field | Type | Notes |
| ----- | ---- | ----- |
| `user` | FK to `AUTH_USER_MODEL` | `on_delete=CASCADE`, `related_name="daily_reviews"` |
| `date` | `DateField` | defaults to `timezone.localdate` |
| `planned` | `TextField` | blank allowed |
| `completed` | `TextField` | blank allowed |
| `missed` | `TextField` | blank allowed |
| `learned` | `TextField` | blank allowed |
| `improve` | `TextField` | blank allowed |
| `tomorrow` | `TextField` | blank allowed |
| `created_at` | `DateTimeField` | `auto_now_add` |
| `updated_at` | `DateTimeField` | `auto_now` |

Constraints and indexes:

- `UniqueConstraint(fields=["user", "date"], name="analytics_one_review_per_user_per_day")`
  — one review per user per day.
- `Index(fields=["user", "-date"])` — fast history listing.
- Ordering is `["-date", "-updated_at"]`.

Helper properties:

- `has_content` — true when at least one prompt was answered.
- `filled_count` — how many of the six prompts were answered.
- `entries` — answered prompts as `{field, label, prompt, answer}` rows, in prompt
  order, for the history view.

The six prompt labels and order are defined once in `REVIEW_FIELDS`,
`REVIEW_PROMPTS` and `REVIEW_LABELS`, and the form is generated from them.

---

## 3. Analytics aggregation

`analytics/services.py` is entirely read-only. It reads records that other phases
own — `TimetableSession`, `AcademicEvent`, `StudySession`, `CRNote` and
`Activity` — so the dashboard can never disagree with the underlying data.

### Windows

`period_bounds(period, today)` returns an inclusive `(start, end)`:

- **daily** — the day itself.
- **weekly** — Monday to Sunday of the current week.
- **monthly** — the calendar month (December is handled correctly).

An unknown period falls back to weekly. `range_label` produces a short, readable
label for the window switch.

### What is summarised

`build_summary(period, today)` returns the full window summary:

- **Study** — planned, completed and missed sessions and minutes, and the
  completion percentage, from `planner.services.totals`.
- **Workload by course** — minutes and bar widths per course, from
  `planner.services.workload_by_course`.
- **Activity counts** — planned, in-progress, completed, missed and cancelled
  journal activities. `rescheduled` rows are excluded so history is not
  double-counted.
- **Activity-type breakdown** — grouped by type with completed/missed/open counts
  and bar widths. The dedicated slices for group discussion, practical and
  personal task are drawn from this breakdown.
- **Assignments** — see below.
- **Calendar activity** — `AcademicEvent` rows in the window grouped by type.
- **CR responsibilities** — `CRNote` rows recorded in the window, grouped by
  status.
- **Missed total** — missed study blocks plus missed activities.

`headline_summaries(today)` returns one compact row per window (planned hours,
completed hours, completion percentage, sessions, missed, activities completed) for
the daily/weekly/monthly cards at the top of the dashboard.

### The two honesty rules, in code

- **Assignments and deadlines.** `AcademicEvent` has no completion flag, so
  `assignment_summary` counts an assignment as completed **only** when a journal
  `Activity` linked to it is completed. Every other item is reported as *upcoming*
  (its date has not passed) or *past* (its date has passed). Each item carries a
  `completed_via_journal` flag so the UI can explain the basis of the number.
- **Practical and engineering work.** There is no separate "engineering" activity
  type, so practical and engineering work is recorded as a `practical` activity and
  is reported under the `practical` slice **and** in the full activity-type
  breakdown. The dashboard states this rather than implying a separate category.

Lectures are never counted as assignments.

---

## 4. Evening daily review

`analytics/views.py` provides the review page and its history.

- The review page defaults to today and accepts `?date=YYYY-MM-DD`. An invalid or
  missing date falls back to today.
- `day_review_data(day)` gathers the day's lectures, study blocks, activities and
  calendar events and computes planned, completed and missed counts. This is the
  factual half of the review, drawn straight from the other phases.
- The written half is the six-prompt `DailyReviewForm`, saved per user and day.
  Saving an existing day updates the same row rather than creating a duplicate.
- Previous/next day navigation is provided, and the history page lists every saved
  review, newest first, scoped to the signed-in user.

The evening-review reminder category from Phase 5 links to the journal; the Phase 6
review page is reached from the Analytics navigation item.

---

## 5. Backup, restore and data export

`backup/services.py` owns the mechanics; `backup/views.py` and the management
commands are thin wrappers.

### Locations

- Backups live in `BACKUP_DIR` (`BASE_DIR / "backups"` by default), which is
  git-ignored. The directory is created on demand.
- `BACKUP_DATABASE_PATH` overrides the live database path. It exists so the restore
  flow can be exercised in tests without touching a running database.

### Create, list, delete

- `backup_database(prefix="academic-hub")` takes a consistent snapshot through
  SQLite's **online backup API** against the connection Django is already using, so
  it is safe while the server is running. Files are named
  `<prefix>-<YYYYMMDD-HHMMSS>.sqlite3`; the prefix is sanitised and a short UUID is
  appended if two snapshots land in the same second.
- `list_backups()` returns every backup, newest first, with size and modified time.
- `resolve_backup(name)` matches the name against a strict pattern
  (`^[A-Za-z0-9][A-Za-z0-9._-]*\.sqlite3$`) and resolves it **inside** the backup
  directory, so a crafted name can never reach another file on disk.
- `delete_backup(name)` deletes one backup after confirmation.

### Validate and restore

- `validate_backup(path)` opens the candidate read-only and confirms SQLite's
  `PRAGMA integrity_check` returns `ok` **and** that it contains the tables this
  project expects (`django_migrations`, `auth_user`, `academics_course`,
  `planner_studysession`, `journal_activity`). A junk file or a database from
  another project is rejected before anything is touched.
- `restore_database(name, safety=True)`:
  1. resolves and validates the candidate;
  2. writes a `pre-restore` safety backup of the current database;
  3. copies the candidate over the live file;
  4. if the copy fails, restores the safety backup and raises `BackupError`.
  - `restart_recommended` is true when the live file Django is using was replaced,
    so the caller can tell the user to restart the server for a clean reconnect.

### Data export

- `export_data()` serialises the whole database to indented JSON via `dumpdata`,
  excluding framework bookkeeping (`contenttypes`, `auth.permission`, `sessions`,
  `admin.logentry`). User data is never excluded. The filename is
  `academic-hub-export-<YYYYMMDD-HHMMSS>.json`.

### Web UI (`/backup/`)

- The list page shows every backup with download, restore and delete actions and a
  "create backup" button.
- **Create** and **delete** are POST-only. Delete requires a confirmation page.
- **Restore** requires a typed confirmation phrase (`RESTORE`) **and** an
  acknowledgement checkbox, is POST-only, validates the candidate first, writes the
  safety backup, and reports success or a rolled-back failure honestly.
- **Download** streams the file as an attachment; an unknown name is a `404`.
- **Export** returns the JSON as a download.

### Management commands

```powershell
# Snapshot the database
.\.venv\Scripts\python.exe manage.py backup_database
.\.venv\Scripts\python.exe manage.py backup_database --prefix nightly

# Restore (destructive; refuses without --yes, writes a safety backup first)
.\.venv\Scripts\python.exe manage.py restore_database academic-hub-20261116-120000.sqlite3 --yes
.\.venv\Scripts\python.exe manage.py restore_database <name> --yes --no-safety   # not recommended

# Export all user data as JSON
.\.venv\Scripts\python.exe manage.py export_data
.\.venv\Scripts\python.exe manage.py export_data --output backup.json
```

### Documented procedure

**To back up:** run `manage.py backup_database`, or press *Create backup* on
`/backup/`. Copy the resulting file in `backups/` somewhere safe — a different
disk or cloud folder. Backups on the same disk as the database do not protect
against disk failure.

**To restore:** stop the server, then either run
`manage.py restore_database <name> --yes` or use the `/backup/` restore page
(type `RESTORE`, tick the box). A `pre-restore` backup is written automatically
first. Restart the server afterwards.

**To export:** run `manage.py export_data --output backup.json`, or download the
JSON from `/backup/export/`. The JSON is portable and can be loaded with
`manage.py loaddata backup.json` after a `migrate`.

---

## 6. Global search

`dashboard/search.py` performs one query against every phase and groups the
results. Each group is capped at `GROUP_LIMIT = 6` and reports a total, so a broad
term stays readable. A blank query returns nothing.

Groups:

| Group | Source | Matches on |
| ----- | ------ | ---------- |
| Courses | `Course` | code, name, description |
| Timetable | `TimetableSession` | course code/name, venue, notes |
| Academic Calendar | `AcademicEvent` | title, location, notes, course |
| Study Sessions | `StudySession` | title, objective, course |
| CR Notebook | `CRNote` | title, description, course, lecturer |
| Quick Capture | `Capture` | content |
| Tasks | `Activity` (`personal_task`) | title, location, course |
| Experience Journal | `Activity` (other types) | title, location, course, reflection fields |

The top-bar search box (on every page) and `/search/` both feed this module. The
**Tasks** group searches journal activities of type `personal_task` because there is
no dedicated Tasks model yet; quick captures are surfaced under **Quick Capture**.
Practical and engineering work is found through the journal, as noted above.

---

## 7. Routes

| URL | Name | Status |
| --- | ---- | ------ |
| `/analytics/` | Analytics dashboard (`?period=daily\|weekly\|monthly`) | **Live** |
| `/analytics/review/` | Evening daily review (`?date=YYYY-MM-DD`) | **Live** |
| `/analytics/review/history/` | Saved reviews | **Live** |
| `/search/` | Global search (`?q=…`) | **Live** |
| `/backup/` | Backup list | **Live** |
| `/backup/create/` | Create a backup (POST only) | **Live** |
| `/backup/export/` | Download JSON export | **Live** |
| `/backup/<name>/download/` | Download a backup | **Live** |
| `/backup/<name>/delete/` | Delete a backup (confirmation, POST) | **Live** |
| `/backup/<name>/restore/` | Restore a backup (typed confirmation, POST) | **Live** |

All of these require authentication. Navigation gains a live **Analytics** item and
a live **Data & Backup** item; the sidebar now has twelve destinations, ten of them
live. The two remaining placeholders are **Tasks and Projects** and **Settings**.

---

## 8. Quality, security and error handling

- **Access control.** Every Phase 6 view is protected with `login_required` and
  tested for it. Search, analytics, review, review history and all backup routes
  redirect anonymous requests to the sign-in page.
- **POST-only mutations.** Backup create is POST-only; delete and restore use a
  confirmation page and are POST-only; restore additionally requires the typed
  phrase and the acknowledgement checkbox. All are CSRF-protected.
- **Input validation.** Restore names are validated against a strict pattern and
  resolved inside the backup directory. Search and period/date parameters are
  validated and fall back to safe defaults.
- **Database integrity.** A restore validates the candidate with SQLite's
  integrity check and a required-table check, and writes a safety backup first.
- **Error pages.** Custom `403.html`, `404.html` and `500.html` templates present a
  calm, on-brand message instead of a stack trace when `DEBUG=False`. The 404 and
  403 pages extend the app shell; the 500 page is standalone because no context
  processors can be trusted during a server error.
- **Accessibility and responsiveness.** The new pages reuse the shared skip link,
  landmarks, labelled controls and single-column responsive layout. Icon-only
  controls carry `aria-label`s.
- **Performance.** Analytics is a small number of aggregate queries over indexed
  date fields; search issues one bounded query per group. Nothing is cached or
  stored, so the numbers always reflect live data.
- **Code organisation.** Aggregation lives in `analytics/services.py`, backup
  mechanics in `backup/services.py`, and search in `dashboard/search.py`. Views are
  thin, and the navigation registry remains the single source of truth.

---

## 9. Integration with Phases 1–5

- **Dashboard** — the top bar gains the global search form; the Analytics and Data
  & Backup navigation items become live.
- **Timetable** — the analytics dashboard reads `TimetableSession` for the day's
  lectures and the daily review pre-fills from them.
- **Calendar** — assignment/deadline completion and calendar activity are read from
  `AcademicEvent`.
- **Planner** — study hours, workload and missed blocks come from `StudySession`
  through the existing `planner.services` helpers.
- **Journal** — activity counts, the type breakdown, CR responsibilities and the
  review pre-fill all read from `journal` records.
- **Notifications** — the evening-review reminder category already exists from
  Phase 5; Phase 6 adds the review page it points toward.

No Phase 1–5 model was modified, and no Phase 1–5 feature was rewritten.

---

## 10. Design

Phase 6 reuses the established design tokens and components. New CSS is appended to
`static/css/app.css` under a marked Phase 6 section, and new icons (`search`,
`database`, `moon`, `sun`) were added to the SVG sprite. The analytics dashboard
uses the shared panel, metric, progress-bar and table components; the review uses
the shared form components; the backup pages use the shared list and confirmation
components. The layout stays responsive down to a single column and works without
JavaScript.

---

## 11. Testing

New Phase 6 tests live in `analytics/tests/` and `backup/tests/`, with additions to
`dashboard/tests.py`.

- **Analytics (36)** — period bounds (including December and monthly), range
  labels, empty windows, study totals and combined missed counts, group/practical/
  personal slices, exclusion of rescheduled activities, workload grouping, the
  journal-linked assignment completion rule, calendar and CR grouping, headline
  rows, and the day-review data. Views cover login protection, the honesty note,
  period switching and fallback, study summaries, the empty state, the six review
  prompts, date handling, create/update, history listing and per-user scoping.
- **Backup (35)** — creation, listing, on-demand directory, prefix sanitisation,
  name-pattern and traversal rejection, missing-backup handling, deletion,
  validation (good file, junk file, missing tables), restore (replacement, safety
  copy, skipping safety, refusing an invalid candidate without touching data), the
  live-path override and in-memory rejection, JSON export contents and exclusions.
  Views cover login protection, list/empty state, POST-only create, download,
  confirmation-based delete, the restore consequences page, cancelled restore,
  confirmed restore, and the JSON export attachment. Commands cover create,
  custom prefix, the `--yes` guard, restore with a safety copy, and export to
  stdout and to a file.
- **Search (9)** — login protection, the empty state, matching across several
  groups, course-code matching, journal-reflection matching, personal tasks being
  separated from the journal, the per-group cap and truncation flag, and the
  no-match state.
- **Error pages (3)** — the custom 404 template with `DEBUG=False`, and direct
  rendering of the 403 and 500 templates.

The complete suite is **427 tests**, all passing on Django 6.1.3 and Python
3.15.2. One weekend-only academic test is skipped when today is not a weekend.

---

## 12. Verification performed

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe manage.py collectstatic --noinput
```

Results:

- `check`: no issues.
- `makemigrations --check`: no changes detected.
- `migrate`: `analytics/0001_initial` applied.
- `test`: **427 tests, OK**.
- `collectstatic`: 2 files copied on the first run; a later run reports 0 copied
  and 137 unmodified.

An authenticated smoke test against the development database confirmed:

- the dashboard, analytics (daily/weekly/monthly), review, review history, search,
  backup list, timetable, calendar, planner, notebook, capture, journal and
  notifications pages all return `200`;
- `/backup/create/` returns `302` and the new backup appears on `/backup/`;
- `/backup/export/` returns `application/json` with an attachment disposition;
- an unknown URL returns `404`, and with `DEBUG=False` it renders the custom
  **"We could not find that page"** template;
- the temporary smoke-test session is cleaned up afterwards.

**Real Web Push delivery was still not verified in this environment** (carried over
from Phase 5): it needs a server reachable over HTTPS (or `localhost`), a browser
that has granted permission and created a subscription, and configured VAPID keys.

---

## 13. Known limitations and boundaries

- **Assignments have no completion flag.** Completion is inferred only from a
  completed, linked journal activity; everything else is reported as upcoming or
  past. The dashboard says so.
- **No dedicated engineering activity type.** Practical and engineering work is
  counted under `practical` and shown in the full breakdown.
- **No dedicated Tasks model.** The search **Tasks** group and the review's
  personal-task progress read journal activities of type `personal_task`. The
  Tasks and Projects module remains a placeholder.
- **Analytics stores nothing.** There are no cached snapshots or historical
  analytics tables; figures are computed live and therefore only describe records
  that still exist.
- **SQLite only.** Backup and restore operate on a single SQLite file; a different
  database backend is rejected with a clear error.
- **Backups are local by default.** Files land in `backups/` next to the database
  and must be copied elsewhere by the operator to survive disk failure.
- **Restore replaces the whole file.** There is no partial or merge restore, and
  the server should be restarted after replacing the live file.
- **Single shared workspace.** Courses, sessions, events, study blocks and journal
  records are workspace-wide; only `DailyReview` rows are per user.
- **Tasks/projects and settings remain placeholders.** These are intentional
  boundaries for the six-phase scope.

These boundaries are intentional and can be extended later without changing the
Phase 1–6 models.
