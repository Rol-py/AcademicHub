# Phase 4 — CR Notebook, Quick Capture and Experience Journal

Phase 4 adds three closely related but deliberately separate tools to the
Academic Hub:

1. **CR Notebook** — durable records of class-representative duties.
2. **Quick Capture** — a one-field inbox for thoughts that must not be lost.
3. **Experience Journal** — outcomes of events, study sessions and tasks, with an
   optional reflection that is saved separately from completion.

The phase builds on the Phase 1 workspace, the Phase 2 timetable and calendar,
and the Phase 3 study planner. It does not change any Phase 1–3 model.

The guiding rule is simple: **record what happened, keep the history, and never
force a reflection.**

---

## 1. Scope delivered

- A dedicated `journal` app containing CR notes, captures, activities and
  append-only activity status history.
- Full CRUD for all three record types, with search, status filters and
  record-specific filters.
- A fast-capture form on the Quick Capture page and the dashboard.
- A status lifecycle for activities: `planned`, `in_progress`, `completed`,
  `missed`, `rescheduled`, `cancelled`.
- Completion and reflection as independent actions.
- Five optional reflection prompts, any subset of which can be answered.
- Rescheduling that preserves the original record and creates a linked
  replacement.
- Explicit deletion confirmation, with an extra history acknowledgement for
  missed or rescheduled activities.
- Prefilled activity creation from the academic calendar, the weekly timetable
  day view and study-block detail pages.
- Dashboard panels for follow-ups, captures, today's activities, historical
  records and recent reflections.
- Live navigation for CR Notebook, Quick Capture and Experience Journal.
- Responsive styling consistent with the existing design system.

Out of scope: notifications, tasks/projects, analytics, settings, per-user data
ownership and automatic reminders.

---

## 2. Data model

`journal/models.py` defines four models. The migration is
`journal/0001_initial.py`.

### `CRNote`

A class-representative record that remains useful over time.

| Field | Purpose |
| --- | --- |
| `title` | Short summary of the instruction, announcement or issue. |
| `category` | Lecturer instruction, announcement, schedule change, academic information, meeting note, follow-up, pending issue, deadline or other. |
| `description` | Full detail of what was said or agreed. Optional. |
| `date` | The day the record applies to. Defaults to today. |
| `course` | Optional `SET_NULL` link to `academics.Course`. |
| `lecturer` | Optional `SET_NULL` link to `academics.Lecturer`. |
| `priority` | `low`, `normal`, `high`, `urgent`. |
| `status` | `open`, `in_progress`, `waiting`, `resolved`, `archived`. |
| `follow_up_date` | Optional date when action or closure is due. |
| `created_at`, `updated_at` | Audit timestamps. |

Validation rules:

- the title is required and trimmed;
- the follow-up date cannot precede the record date;
- closed records (`resolved`, `archived`) are never shown as overdue.

Display helpers expose human labels, active/closed state, overdue/today/soon
follow-up state and an index on `(status, follow_up_date)`.

### `Capture`

The smallest useful note. It intentionally has almost no structure.

| Field | Purpose |
| --- | --- |
| `content` | The captured text. Required and trimmed. |
| `category` | `idea`, `reminder`, `academic`, `project`, `personal`, `task`, `other`. Defaults to `idea`. |
| `status` | `inbox`, `organised`, `archived`. Defaults to `inbox`. |
| `created_at`, `updated_at` | Timestamps. |
| `organised_at` | Set when the capture moves to `organised`; cleared when it returns to the inbox. |

Captures are ordered newest first and indexed on `(status, -created_at)`.

### `Activity`

One scheduled event plus, separately, its optional reflection.

| Field | Purpose |
| --- | --- |
| `title` | What the activity is. Required and trimmed. |
| `activity_type` | Lecture, study session, group discussion, practical, university event, meeting, personal task, assignment or other. |
| `course` | Optional `SET_NULL` link to a course. |
| `date` | Scheduled date. Defaults to today. |
| `start_time`, `end_time` | Optional local times. Both blank means an all-day activity. |
| `location` | Optional room, venue or online location. |
| `status` | See the lifecycle below. Defaults to `planned`. |
| `completed_at` | Set when the activity is completed, even with no reflection. |
| `accomplished` | Reflection prompt 1. |
| `learning` | Reflection prompt 2. |
| `challenges` | Reflection prompt 3. |
| `improvements` | Reflection prompt 4. |
| `additional_notes` | Reflection prompt 5. |
| `reflection_updated_at` | Set when at least one reflection answer exists; cleared when all are emptied. |
| `timetable_session` | Optional link to the lecture that suggested the activity. |
| `academic_event` | Optional link to the calendar event that suggested it. |
| `study_session` | Optional link to the study block that suggested it. |
| `rescheduled_from` | Links a replacement to the original activity. |
| `rescheduled_to` | The new date chosen for a rescheduled original. |
| `reschedule_note` | Why the original was moved. |
| `created_at`, `updated_at` | Audit timestamps. |

Validation rules:

- the title is required and trimmed;
- an end time requires a start time;
- the end time must be later than the start time;
- activities are ordered by date, start time and title.

Reflection text is trimmed before it is counted. Whitespace-only answers do not
count as a reflection.

### `ActivityStatusChange`

An append-only audit trail.

| Field | Purpose |
| --- | --- |
| `activity` | `CASCADE` link to the activity. |
| `from_status` | Previous status, blank for the creation entry. |
| `to_status` | New status. |
| `note` | Optional short explanation. |
| `changed_at` | Automatic timestamp. |

Every activity receives a creation entry. Every later transition appends a new
row. The timeline on the detail page renders this history in order.

---

## 3. Activity lifecycle and history

### Allowed transitions

| Target status | Allowed from |
| --- | --- |
| `in_progress` | `planned` |
| `completed` | `planned`, `in_progress` |
| `missed` | `planned`, `in_progress` |
| `cancelled` | `planned`, `in_progress` |
| `planned` (reopen) | `completed`, `missed`, `cancelled` |

`rescheduled` cannot be chosen from a status button. It is only set by the
rescheduling flow, which also creates the replacement and writes the history
entry. This prevents an activity from being marked rescheduled without a new
date.

Direct status changes are POST-only and CSRF-protected. Invalid transitions leave
the record unchanged and explain why.

### Completion

Marking an activity completed:

- sets `status="completed"`;
- sets `completed_at` the first time it is completed;
- appends a `ActivityStatusChange` row;
- does **not** require, create or modify a reflection.

Reopening a completed activity clears `completed_at` and appends another history
entry.

### Reflections

The reflection page contains five optional prompts:

1. What did you accomplish?
2. What knowledge or experience did you gain?
3. What challenges did you encounter?
4. What should you improve next time?
5. Additional notes.

Saving a reflection changes only the reflection fields and
`reflection_updated_at`. It never changes the status. Emptying every field clears
the reflection and its timestamp while leaving the activity, its history and its
status intact. This makes “completed without a reflection” a valid, first-class
state.

### History preservation

Missed and rescheduled records are treated as history:

- they remain visible in the journal, with status and history filters;
- they are marked visually, and rescheduled records show where they moved;
- a rescheduled record cannot be edited; the replacement is edited instead;
- deleting a missed or rescheduled activity requires an extra
  `confirm_history` acknowledgement in addition to the normal confirmation page.

Deletion is always explicit and irreversible. The normal delete page names the
record and requires a POST. The extra acknowledgement makes it harder to erase
the part of the journal that records what actually happened.

---

## 4. Rescheduling

Only a `planned` or `missed` activity can be rescheduled, and only while it has no
linked replacement.

The reschedule flow:

1. shows the original date and the proposed new date side by side;
2. requires a new date different from the original;
3. accepts an optional reason;
4. inside one transaction, creates a new `planned` activity with the same title,
   type, course, times, location and source links;
5. links the replacement through `rescheduled_from`;
6. sets the original to `rescheduled`, records `rescheduled_to` and
   `reschedule_note`, and appends both history entries.

The original date and record are never overwritten. Reflections stay attached to
the original. If plans change again, the replacement is moved rather than moving
the original a second time.

---

## 5. CR Notebook behaviour

The notebook is designed for the responsibilities that come with being a class
representative:

- lecturer instructions;
- class announcements;
- schedule changes;
- important academic information;
- class meeting notes;
- follow-up responsibilities;
- pending issues;
- deadlines.

The list page supports free-text search across title, description, course code,
course name and lecturer name, plus status, priority and category filters. A
summary strip counts total, active, overdue, due-soon and resolved/archived
records. Records are ordered by date and creation time.

The detail page shows the full description, course and lecturer links, priority,
status and follow-up information, plus one-click status actions and the delete
route. Follow-up dates are surfaced on the dashboard when they are overdue or due
within the next fortnight.

---

## 6. Quick Capture behaviour

Quick capture is deliberately the lowest-friction form in the app:

- one required textarea;
- an optional category that defaults to `idea`;
- a save button that returns the student to where they were.

It is available from:

- the Quick Capture page;
- the dashboard;
- the mobile navigation.

The inbox lists captures newest first with search, status and category filters.
Each capture can be moved to `organised` or `archived`, returned to the inbox,
edited or deleted. Organising sets `organised_at`; returning to the inbox clears
it. Nothing is automatically discarded, and capture content is never required to
have a date, course or project.

The quick-capture POST view validates blank content and only redirects to local
URLs. A missing category is filled with `idea`, so a minimal mobile form can omit
the field entirely.

---

## 7. Integration with Phases 1–3

### Dashboard

The dashboard now includes:

- quick-capture form posting directly to the journal inbox;
- CR status in the welcome area;
- stat cards for activities, reflections, open CR records and unsorted captures;
- a CR follow-up panel;
- today's activities, history needing review and recent reflections;
- links to record a new activity or CR note;
- Phase 4 checklist items.

### Academic calendar

Calendar event rows link to “Record outcome”, which opens the activity form
prefilled with the event title, type, course, date, times and location. The event
is stored as `academic_event`, so the journal entry keeps a link back.

### Timetable and planner day view

Lectures and calendar items in the planner day view link to prefilled activity
creation. A timetable lecture supplies its course, weekday, times and venue; a
requested date can override the next occurrence. The optional `timetable_session`
link is preserved.

### Study planner

Study-block detail and day-view rows link to “Record experience”, prefilled with
the block title, course, date and times and linked through `study_session`.
Planner status and journal status remain independent: completing a study block
does not create an activity, and recording an activity does not mark a study
block complete.

---

## 8. Routes

| Route | Name | Purpose |
| --- | --- | --- |
| `/notebook/` | `journal:notebook_list` | CR records with filters. |
| `/notebook/add/` | `journal:notebook_create` | Add a CR record. |
| `/notebook/<pk>/` | `journal:notebook_detail` | Record detail and status actions. |
| `/notebook/<pk>/edit/` | `journal:notebook_update` | Edit a CR record. |
| `/notebook/<pk>/delete/` | `journal:notebook_delete` | Confirmed deletion. |
| `/notebook/<pk>/status/<status>/` | `journal:notebook_status` | POST-only status change. |
| `/capture/` | `journal:capture_list` | Capture inbox with filters. |
| `/capture/add/` | `journal:capture_create` | Full capture form. |
| `/capture/quick/` | `journal:capture_quick` | One-field POST from dashboard/mobile. |
| `/capture/<pk>/edit/` | `journal:capture_update` | Edit a capture. |
| `/capture/<pk>/delete/` | `journal:capture_delete` | Confirmed deletion. |
| `/capture/<pk>/status/<status>/` | `journal:capture_status` | POST-only status change. |
| `/journal/` | `journal:activity_list` | Activity journal with filters. |
| `/journal/add/` | `journal:activity_create` | Record an activity; supports prefill. |
| `/journal/<pk>/` | `journal:activity_detail` | Outcome, reflection and history. |
| `/journal/<pk>/edit/` | `journal:activity_update` | Edit a non-rescheduled activity. |
| `/journal/<pk>/reflect/` | `journal:activity_reflect` | Optional reflection form. |
| `/journal/<pk>/reschedule/` | `journal:activity_reschedule` | Move and preserve history. |
| `/journal/<pk>/delete/` | `journal:activity_delete` | Confirmed deletion. |
| `/journal/<pk>/status/<status>/` | `journal:activity_status` | POST-only status change. |

Every view is `login_required`. Every mutating action is POST-only and
CSRF-protected. Successful mutations use Django messages, and redirects honour
only local `next` targets.

### Delete flow

- CR notes and captures use the shared confirmation template.
- Activities use the same template with `require_history_confirmation` when the
  status is `missed` or `rescheduled`.
- The activity’s status history cascades with the activity, so deletion removes
  the audit trail as well. That is why the extra acknowledgement exists.

---

## 9. Design

Phase 4 reuses the established design tokens and components. New CSS is appended
to `static/css/app.css` under a marked Phase 4 section:

- warning and informational alerts;
- category, accent and priority treatments;
- follow-up chips for overdue, today and soon;
- record lists for CR notes;
- quick-capture panels and inbox items;
- activity cards with date blocks and reflection excerpts;
- reflection entries;
- the status timeline;
- reschedule source/target preview;
- responsive rules down to a single column.

New icons (`inbox`, `archive`, `target`, `repeat`) were added to the existing SVG
sprite. No JavaScript is required for any Phase 4 feature; the existing drawer,
focus and filter helpers continue to work.

---

## 10. Testing

`journal/tests/` contains **74 tests**:

- **Models (24)** — defaults and labels, trimming, required titles/content,
  follow-up validation and states, closed-record behaviour, capture
  organise/archive timestamps, activity time validation, reflection counting,
  status flags and transition boundaries, reschedule eligibility and status
  history labels.
- **Views (50)** — login protection for every route, navigation active states,
  CR list/create/update/filter/status/delete, capture list/quick/create/edit/
  status/delete and safe redirects, activity list/create/prefill/detail/update,
  status transitions, reflection save and clear, reschedule creation and
  history, double-reschedule blocking, editable-state rules, filter combinations
  and the history acknowledgement on deletion.

The complete suite is **261 tests**, all passing on Django 6.1.3 and Python
3.15.2, with one weekend-only academic test skipped when today is not a weekend.

---

## 11. Verification performed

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
- `migrate`: `journal/0001_initial` applied.
- `test`: 261 tests, OK (1 skipped).
- `collectstatic`: 2 files copied on the first run; final run reports 0 copied and
  134 unmodified.

---

## 12. Known limitations and boundaries

- **Workspace-wide data.** Journal records are shared by the local account, like
  courses, timetable sessions and study blocks.
- **No reminders or notifications.** Follow-up dates and today's activities are
  surfaced in the UI but not emailed or pushed.
- **No rich text or attachments.** Notes and reflections are plain text.
- **Rescheduling is one step at a time.** The original stays as history, and the
  replacement must be moved if plans change again.
- **Deletion is permanent.** There is no trash or restore flow; the extra history
  acknowledgement is the safeguard.
- **No automatic activity creation.** Linking a calendar event, lecture or study
  block only prefills the form. The student chooses what to record.
- **No per-module analytics.** Counts and recent items appear on the dashboard,
  but there is no Phase 4 reporting view.

These boundaries are intentional for Phase 4 and can be extended later without
changing the Phase 1–3 foundations.
