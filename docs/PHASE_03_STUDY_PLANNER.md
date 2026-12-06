# Phase 3 — Study Planner

Phase 3 adds a personal study planner that sits beside the Phase 1 workspace and
Phase 2 academic management. It does not change the timetable model: lectures
still live in `academics.TimetableSession`, while study blocks live in the new
`planner.StudySession` model.

The planner answers one question: **when will I actually study, and what
happened to the time I planned?**

Completing a study block records time set aside. It is a planning signal, not a
grade, and it never means the subject is mastered.

---

## 1. Scope delivered

- One-off study blocks and weekly recurring plans.
- Every block is allocated to a course and records a duration and an objective.
- Weekly and daily study-plan views.
- Planned, completed, remaining and missed study-hour tracking.
- Workload by course with proportional bars.
- Conflict detection against lectures, timed calendar events and other study
  blocks.
- Status lifecycle: `planned`, `completed`, `missed`, `cancelled`,
  `rescheduled`.
- History preservation for missed and rescheduled blocks.
- Smart rescheduling with suggestions, explanations and explicit approval.
- Dashboard integration: today, upcoming, planned vs completed hours, missed
  blocks and next-seven-day workload.
- Dark, responsive UI consistent with the existing design system.

Out of scope: notifications, drag-and-drop planning, analytics dashboards,
per-user ownership and integration with the coming-soon modules.

---

## 2. Data model

`planner/models.py` defines one model.

### `StudySession`

| Field | Purpose |
| --- | --- |
| `course` | `PROTECT` foreign key to `academics.Course`. |
| `title` | Short focus for the block. |
| `objective` | What the student intends to work through. Optional. |
| `date` | Calendar date of the block. Any weekday. |
| `start_time` / `end_time` | Local time. Validated to fit 06:00–22:00. |
| `status` | `planned`, `completed`, `missed`, `cancelled`, `rescheduled`. |
| `recurrence_group` | UUID shared by occurrences of one weekly plan. |
| `rescheduled_from` | Links a replacement to the missed original. |
| `reschedule_note` | Why the approved replacement slot was chosen. |
| `created_at`, `updated_at` | Audit timestamps. |

Database constraints:

- `end_time > start_time` (`planner_end_after_start`).
- At most one occurrence per `recurrence_group` per date
  (`planner_one_occurrence_per_day`).
- Index on `(date, status)`.

Statuses that occupy time and can clash: `planned` and `completed`.
Statuses that count towards committed workload: `planned`, `completed` and
`missed`. `cancelled` and `rescheduled` are excluded so replaced originals and
deliberately dropped blocks do not double-count.

### Why there is no series model

Occurrences are the unit of truth. A weekly plan is expanded once at creation
into ordinary rows sharing a `recurrence_group`. Editing, completing, missing or
rescheduling one occurrence never changes the others. This keeps the data model
small and the history honest. The trade-off is that changing the shape of a
whole series requires creating a new plan; Phase 3 deliberately favours safety
over bulk editing.

### Why lectures stay separate

A lecture is an external commitment. A study block is a personal intention. If
they shared a table, marking a study block complete, missed or cancelled would
either mutate the timetable or force nullable lecture-only fields onto every
block. Keeping them apart means the Phase 2 timetable remains authoritative and
untouched.

---

## 3. Recurrence

`planner/recurrence.py` expands a weekly plan:

- the plan has a first date, one or more weekdays and a last date;
- only dates inside that range on the selected weekdays are created;
- a plan is capped at 366 days and 200 occurrences;
- no occurrences are written unless every occurrence passes conflict checks.

`build_recurrence_dates()` is pure and unit-tested. `recurrence_label()` produces
readable text such as “Every Mon, Wed and Fri”.

The creation form validates the whole expansion before saving. If any occurrence
clashes, the form lists up to four conflicting dates and rejects the plan. This
prevents a partially valid weekly plan from being created.

---

## 4. Conflict detection

`planner/conflicts.py` checks three sources for the same date:

1. **Lectures** — `TimetableSession` rows for Monday–Friday. Weekend study
   blocks never clash with the Monday–Friday teaching grid.
2. **Timed calendar events** — `AcademicEvent` rows with both start and end
   times.
3. **Other study blocks** — `planned` and `completed` blocks on the same date.

An overlap is strict: `start_a < end_b and end_a > start_b`, so adjacent blocks
(for example 18:00–19:00 and 19:00–20:00) do not conflict.

`annotate_conflicts()` batches the related queries and returns
`{"session", "conflicts"}` rows for templates, avoiding one query per block.
`session_conflicts()` handles a single block for forms and detail pages.

Conflicts block creation and edits. Existing blocks also display conflict flags
dynamically, so a block can reveal a new clash after a lecture or another block
is added later. The dashboard and weekly board surface these flags rather than
silently hiding them.

---

## 5. Rescheduling

Rescheduling is deliberately a two-step flow.

### Step 1 — Mark missed

A planned block can be marked `missed`. The original row is kept unchanged apart
from its status. Nothing is moved.

### Step 2 — Review and approve

`find_free_slots()` looks ahead 14 days:

- the block's duration is preserved;
- each day is checked from today onwards;
- the original start time is tried first, then the rest of the 06:00–22:00
  window in 30-minute steps;
- slots already past today are skipped;
- the original start time on the original date is never offered;
- the first free window on each day is returned, so suggestions spread across
  days instead of clustering;
- each suggestion carries a human explanation, for example “Tomorrow at the same
  start time as the missed block. No lecture, calendar event or planned study
  block overlaps.” or “In 3 days — the nearest free 90-minute window that day.”

The view recomputes suggestions on POST. A new block is created only when all of
these are true:

- the original is still `missed`;
- the submitted slot is one of the current suggestions;
- the approval checkbox is ticked.

On approval, inside one transaction:

- a replacement `StudySession` is created with the same course, title and
  objective, the chosen date and time, `status="planned"`,
  `rescheduled_from=original` and the optional note;
- the original becomes `status="rescheduled"`.

The original is never edited into the new time. It remains in history and cannot
be reopened because a replacement already exists.

---

## 6. Views and routes

| Route | Name | Purpose |
| --- | --- | --- |
| `/planner/` | `planner:week` | Weekly board, totals and workload. |
| `/planner/day/` | `planner:day_today` | Redirect to today's dated page. |
| `/planner/day/<date>/` | `planner:day` | Daily plan with lectures and events. |
| `/planner/add/` | `planner:session_create` | One-off or weekly creation. |
| `/planner/<pk>/` | `planner:session_detail` | Details, history and actions. |
| `/planner/<pk>/edit/` | `planner:session_update` | Edit one planned block. |
| `/planner/<pk>/delete/` | `planner:session_delete` | Confirmed deletion. |
| `/planner/<pk>/complete/` | `planner:session_complete` | POST-only status change. |
| `/planner/<pk>/miss/` | `planner:session_miss` | POST-only status change. |
| `/planner/<pk>/cancel/` | `planner:session_cancel` | POST-only status change. |
| `/planner/<pk>/reopen/` | `planner:session_reopen` | POST-only, conflict-checked. |
| `/planner/<pk>/reschedule/` | `planner:session_reschedule` | Suggestions and approval. |

Every view is `login_required`. Every mutating action is POST-only and
CSRF-protected.

### Status rules

| Current | Allowed actions |
| --- | --- |
| `planned` | edit, complete, miss, cancel, delete |
| `missed` | reschedule, reopen, delete |
| `completed` | reopen, delete |
| `cancelled` | reopen, delete |
| `rescheduled` | delete only; kept as history |

Reopening is blocked when the slot now clashes with a lecture, event or another
study block. The block keeps its previous status and the error explains why.

Deleting a missed original that already produced a replacement is allowed, but
the UI warns that the replacement stays in the planner. The replacement’s
`rescheduled_from` becomes `NULL` because the foreign key uses `SET_NULL`.

---

## 7. Daily and weekly views

### Week board

- Monday–Sunday columns, with weekends visually quieter and today highlighted.
- Each day shows its lectures, study chips and a calendar-item count.
- Study chips show time, title, course, status and a conflict flag.
- Stat cards summarise planned hours, completed hours, missed blocks and
  remaining hours for the week.
- Workload by course lists planned hours, session counts and completion.

### Day view

- Study blocks in time order with objective, status and conflict notes.
- Inline POST buttons for complete and miss.
- A reschedule button for missed blocks.
- Side panels for that day's lectures and calendar events.
- Previous/next day navigation and a link back to the week.

### Dashboard

The dashboard now adds:

- study-planner status in the welcome area;
- planned study, completed study, today's blocks and missed blocks stat cards;
- today's study blocks and the next seven days;
- workload by course for the next seven days;
- a missed-block list linking straight to rescheduling;
- Phase 3 checklist wording.

---

## 8. Design

Phase 3 reuses the Phase 1 design tokens and components. New CSS is appended to
`static/css/app.css` under a clearly marked Phase 3 section:

- status badges (`state`, `state--planned`, etc.);
- weekly board and study chips;
- daily list, detail layout and aside lists;
- workload bars;
- reschedule slot cards;
- dashboard study widgets;
- responsive breakpoints down to one column.

JavaScript in `static/js/app.js` only toggles recurrence fields when “Repeats
weekly” is selected. All forms, status actions and rescheduling work without
JavaScript.

---

## 9. Testing

`planner/tests/` contains 47 tests:

- **Models** — duration, labels, study-window validation, title trimming,
  one-occurrence-per-day constraint.
- **Recurrence** — date expansion, empty/inverted ranges, readable labels.
- **Conflicts** — lecture, weekend, calendar event, other study block,
  completed vs cancelled occupancy, batched annotation, free-slot generation and
  the 06:00–22:00 window.
- **Summaries** — planned/completed/missed totals, excluded statuses, workload
  grouping and bar widths, week bounds.
- **Views** — access control, week/day rendering, invalid week parameter,
  navigation, conflict flags, one-off and recurring creation, recurring
  conflict rejection, required repeat fields, per-occurrence editing,
  non-planned edit blocking, confirmed deletion, POST-only status actions,
  reopen conflict blocking, reschedule suggestions, no approval = no change,
  approval creates a linked replacement, and rescheduled blocks cannot be
  rescheduled again.

The full suite is **185 tests**, all passing on Django 6.1.3 and Python 3.15.2,
with one weekend-only academic test skipped when today is not a weekend.

---

## 10. Verification performed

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
- `migrate`: `planner/0001_initial` applied.
- `test`: 185 tests, OK (1 skipped).
- `collectstatic`: 3 files copied, 131 unmodified.

---

## 11. Known limitations and boundaries

- **No series-wide editing.** Each occurrence is independent by design.
- **No reminders or notifications.** The planner shows what is planned; it does
  not send alerts.
- **Fixed study window.** Blocks must fit 06:00–22:00 even though lectures allow
  only 07:00–20:00 Monday–Friday.
- **Rescheduling looks 14 days ahead.** If no free slot exists, the student is
  told so and can free time manually.
- **Workspace-wide data.** Study blocks are not per-user, matching the existing
  single-account design.
- **No automatic rescheduling.** Approval is always required, and the original
  block is never mutated into the new time.
- **No mastery claims.** Completed study hours are time tracking only.

These boundaries are intentional for Phase 3 and can be extended in later
phases without changing the timetable or authentication foundations.
