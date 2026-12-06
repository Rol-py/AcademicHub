# Phase 7 — Tasks & Projects, Settings and Colour Themes

Phase 7 finishes the two modules earlier phases deliberately left as placeholders
— **Tasks & Projects** and **Settings** — and makes the whole workspace genuinely
themeable with **five colour appearances**: Dark, Light and three colour
combinations (Cream, Azure and Emerald). It is an extension of the
six-phase project, not a replacement: every Phase 1–6 feature and model is
preserved, and nothing was rewritten.

The phase adds two new apps, `tasks` and `preferences`, and reworks the styling
layer of `static/css/app.css` so that colour is expressed through tokens instead
of hardcoded literals. No Phase 1–6 model is changed; the only edits to earlier
phases are additive integrations (dashboard panels, global search groups, calendar
deadlines, reminder candidates, analytics metrics and the sign-in landing page).

The guiding rules:

1. **A task is *what*, not *when*.** Lectures, calendar events and study blocks
   describe scheduled time. A task describes a piece of work and whether it is
   finished. Tasks never duplicate those records.
2. **Progress is derived, never stored.** A project's progress is computed from
   its tasks, so it can never drift from reality.
3. **Every setting does something.** Nothing on the Settings page is decorative —
   each value is read back by the code that acts on it.
4. **The theme is applied before the first paint.** There is no flash of the wrong
   colours on load.

---

## 1. Scope delivered

- A new `tasks` app with three models (`Project`, `Task`, `TaskStatusChange`) and
  full task and project CRUD, subtasks, status transitions with history, filtering,
  a task dashboard and a project detail board.
- A new `preferences` app with one model (`UserPreference`) and a five-section
  Settings surface: Profile, Appearance, Notifications (summary), Academic and
  Application, plus a password-change page built on Django's `PasswordChangeView`.
- A complete five-appearance theme system: a pre-paint boot script, a tokenised
  stylesheet with a `[data-theme="dark"]`/`light`/`cream`/`azure`/`emerald`
  palette each, a topbar quick toggle and a Settings → Appearance swatch picker.
  Both persist to the account and the browser.
- Integrations into the existing phases: dashboard task panels, global-search
  **Tasks** and **Projects** groups, task deadlines on the academic calendar, task
  reminder candidates and briefing counts, task metrics in analytics, and the
  sign-in landing-page preference.
- A shell polish pass: a labelled sidebar by default at every width, with a
  wide-screen toggle that collapses it to an icon rail with hover/focus tooltips
  (off-canvas labelled drawer below 1024 px), smooth eased transitions, modern
  Segoe UI Variable typography, a "coded with love ♥ Encom 2026" footer credit in
  concrete grey, and a bare `/health` probe alias.

Out of scope: registration and password reset, per-user data ownership, real Web
Push delivery (still environment-limited), drag-and-drop, file attachments and
production deployment configuration.

---

## 2. Data model

### `tasks` app — migration `tasks/0001_initial.py`

#### `Project`

| Field | Type | Notes |
| ----- | ---- | ----- |
| `name` | `CharField(180)` | whitespace-collapsed on save and clean |
| `description` | `TextField` | blank allowed |
| `start_date` | `DateField` | null/blank |
| `target_date` | `DateField` | null/blank; may not precede `start_date` |
| `status` | `CharField` | `planning` (default), `active`, `on_hold`, `completed` |
| `priority` | `CharField` | `low`, `medium` (default), `high`, `urgent` |
| `is_archived` | `BooleanField` | default `False` |
| `created_at` / `updated_at` | `DateTimeField` | `auto_now_add` / `auto_now` |

Indexes: `(is_archived, status)` and `(-updated_at)`. Ordering:
`["is_archived", "name"]`.

Derived properties (all read-only): `task_count`, `completed_task_count`,
`outstanding_task_count`, `overdue_task_count`, `progress_percent` (completed ÷
non-cancelled tasks), `next_deadline`, `is_open`, `is_completed`, `is_overdue`,
`days_remaining`, `target_label` and the `status_css` / `priority_css` class maps.

#### `Task`

| Field | Type | Notes |
| ----- | ---- | ----- |
| `title` | `CharField(200)` | whitespace-collapsed |
| `description` | `TextField` | blank allowed |
| `course` | FK `academics.Course` | `SET_NULL`, related name `tasks` |
| `project` | FK `Project` | `SET_NULL`, related name `tasks` |
| `parent` | FK `self` | `CASCADE`, related name `subtasks` (one level only) |
| `start_date` | `DateField` | null/blank |
| `deadline` | `DateField` | null/blank |
| `deadline_time` | `TimeField` | null/blank; requires a `deadline` |
| `priority` | `CharField` | `low`, `medium` (default), `high`, `urgent` |
| `status` | `CharField` | `not_started` (default), `in_progress`, `completed`, `cancelled` |
| `completed_at` | `DateTimeField` | set automatically; cleared when reopened |
| `created_at` / `updated_at` | `DateTimeField` | `auto_now_add` / `auto_now` |

Constraints and indexes:

- `CheckConstraint(condition=Q(parent__isnull=True) | ~Q(pk=F("parent_id")), name="task_parent_is_not_itself")`.
- `Index(status, deadline)`, `Index(project, status)`, `Index(-created_at)`.
- Ordering: `["status", "deadline", "-priority", "title"]`.

Validation (`clean`): a title is required; a deadline may not precede the start
date; a deadline time requires a deadline; a task cannot be its own parent; and a
subtask cannot itself have subtasks (nesting is capped at one level).

`save()` normalises the title and stamps or clears `completed_at` whenever the
status becomes or leaves `completed`, so the completion date is always honest even
if the task is edited directly.

Derived properties: `status_css`, `priority_css`, `status_label`, `is_open`,
`is_closed`, `is_completed`, `is_subtask`, `has_subtasks`, `subtask_count`,
`completed_subtask_count`, `subtask_progress_percent`, `is_overdue`, `is_due_today`,
`is_due_soon`, `due_state` (`overdue` / `today` / `soon` / `scheduled` / `""`),
`deadline_label`, `start_label`, `days_remaining`, `can_complete`, `can_reopen` and
`priority_rank`.

#### `TaskStatusChange`

An append-only record of a task moving between statuses. Fields: `task` (FK,
`CASCADE`, related name `status_changes`), `from_status` (blank = creation),
`to_status`, `note` and `changed_at` (`auto_now_add`). Ordering:
`["changed_at", "pk"]`. `from_label` returns "Created" for an empty `from_status`.

### `preferences` app — migrations `preferences/0001_initial.py`, `0002_alter_userpreference_default_timezone.py` and `0003_alter_userpreference_theme.py`

#### `UserPreference` (one row per user, created on first use)

| Group | Field | Default | Effect |
| ----- | ----- | ------- | ------ |
| Appearance | `theme` | `dark` | `dark` / `light` / `cream` / `azure` / `emerald` |
| Academic | `default_timezone` | deployment default | seeds a new `NotificationPreference` |
| Academic | `default_study_reminder_minutes` | `30` | seeds the study lead time |
| Academic | `default_task_priority` | `medium` | pre-selected on a new task |
| Academic | `default_task_status` | `not_started` | pre-selected on a new task |
| Application | `show_completed_tasks` | `True` | task list hides completed tasks when off |
| Application | `default_landing_page` | `dashboard` | where sign-in lands |

`updated_at` is `auto_now`. Class methods: `for_user` (get-or-create) and
`get_for_user` (read-only, returns `None` for anonymous users so rendering a page
never writes a row). Helpers: `theme_label`, `theme_mode` / `is_light` (map the
appearance to its light/dark family) and `landing_url_name`. `THEME_MODES` holds
the id → family map and `THEMES` the picker metadata (label, description,
swatches). Migration `0003` retires the old `system` value: existing rows are
normalised to `dark` before the choices are narrowed.

---

## 3. Tasks and projects

`tasks/views.py` is a thin set of function views over the models; the summaries
live in `tasks/services.py` and the history writes in `tasks/history.py`.

### Task dashboard and list (`/tasks/`)

- Headline figures from `task_summary(today)`: totals per status, open count,
  overdue, due today, due in the next 7 days, completed this week and percent
  complete.
- An **attention** list (`attention_tasks`) of open tasks overdue or due within
  seven days, soonest first, and separate **upcoming** and **overdue** lists.
- A filterable list. Filters: free-text `q` (title, description, project name,
  course code/name), `status` (including the special `open` value), `priority`,
  `due` (`overdue` / `today` / `week` / `none`), `project` and `course`. Completed
  tasks are hidden by default unless the user's `show_completed_tasks` preference
  is on or a status filter is chosen.
- Top-level tasks only: subtasks are shown on their parent's detail page, never in
  the main list.

### Task CRUD and status

- **Create** (`/tasks/add/`) and **update** (`/tasks/<pk>/edit/`) use `TaskForm`.
  The create form pre-fills the project (`?project=`), the parent's project
  (`?parent=`), the deadline (`?date=`) and the academic defaults from
  `UserPreference`.
- **Detail** (`/tasks/<pk>/`) shows the task, its subtasks, its status history and
  an inline add-subtask form.
- **Delete** (`/tasks/<pk>/delete/`) is a confirmation page; deleting a task
  cascades to its subtasks and its history.
- **Status** (`/tasks/<pk>/status/<status>/`, POST only) moves a task through an
  approved transition set:

  | To | Allowed from |
  | -- | ------------ |
  | `in_progress` | `not_started` |
  | `completed` | `not_started`, `in_progress` |
  | `cancelled` | `not_started`, `in_progress` |
  | `not_started` (reopen) | `in_progress`, `completed`, `cancelled` |

  Every accepted change is appended to `TaskStatusChange`, and completing stamps
  `completed_at`. Invalid or unknown statuses and no-op transitions are refused
  with a message rather than a silent write.
- **Subtasks** (`/tasks/<pk>/subtasks/add/`, POST only) inherit the parent's
  project and course and are capped at one level deep.

### Projects

- **List** (`/projects/`) with a status filter, a name/description search and an
  archive toggle. Archived projects are hidden unless `?archived=1`.
- **Create / edit** (`/projects/add/`, `/projects/<pk>/edit/`) use `ProjectForm`.
- **Detail** (`/projects/<pk>/`) shows progress, the next deadline, outstanding
  tasks and a four-column board (Not started / In progress / Completed /
  Cancelled).
- **Archive / restore** (`/projects/<pk>/archive/`, POST only) flips
  `is_archived`; the project and its tasks are kept.
- **Delete** (`/projects/<pk>/delete/`) removes the project but **keeps its
  tasks** — the tasks' `project` becomes `NULL` (`SET_NULL`).

### Derived summaries (`tasks/services.py`)

`task_summary`, `project_summary`, `attention_tasks`, `upcoming_tasks`,
`overdue_tasks`, `tasks_due_between` and `completion_metrics` are all read-only
aggregates. Nothing about tasks or projects is cached or stored, so the dashboard,
the task list, the calendar, the reminder scheduler and analytics always agree.

---

## 4. Settings

The Settings surface lives in the `preferences` app under `/settings/`, with five
sections plus password change. The notifications section is deliberately a summary
that links to the existing notification pages rather than a second copy of them.

| Section | URL | What it does |
| ------- | --- | ------------ |
| Profile | `/settings/` | Update first name, last name and email (`ProfileForm`); email clashes are rejected. |
| Appearance | `/settings/appearance/` | Choose one of five colour appearances (Dark, Light, Cream, Azure, Emerald) from a swatch picker (`AppearanceForm`). |
| Theme (JSON) | `/settings/theme/` | POST-only endpoint used by the topbar quick toggle. |
| Notifications | `/settings/notifications/` | Read-only summary of the eight reminder categories, active device count and push readiness, with links to the full pages. |
| Academic | `/settings/academic/` | Default timezone, study-reminder lead time and default task priority/status. |
| Application | `/settings/application/` | Show-completed-tasks and landing page. |
| Password | `/settings/password/` | `AcademicPasswordChangeView` built on Django's `PasswordChangeView` / `PasswordChangeForm`. |

Every value is read back by the code that acts on it:

- `default_timezone` and `default_study_reminder_minutes` seed a new
  `NotificationPreference` through `NotificationPreference.for_user` (a lazy import
  keeps the two apps decoupled).
- `default_task_priority` and `default_task_status` pre-fill the new-task form.
- `show_completed_tasks` controls whether the task list hides completed tasks.
- `default_landing_page` is honoured by `AcademicLoginView.get_success_url`, so
  choosing *Tasks and projects* takes you there straight after signing in (unless
  an explicit `next` is present).
- `theme` drives the appearance of every page (see below).

The theme JSON endpoint validates the value against the choice set, returns
`{"ok": true, "theme": …}` on success and `400` for an unknown or malformed body,
and never creates a preference row for a request that fails validation.

---

## 5. Five colour appearances

The Appearance setting offers **five** palettes — two classic modes and three
colour combinations:

| Id | Label | Family | Look |
| -- | ----- | ------ | ---- |
| `dark` | Dark | dark | The original low-light workspace: deep navy with calm indigo. |
| `light` | Light | light | A bright, high-contrast surface for daytime use. |
| `cream` | Cream | light | Warm cream paper with modern brown and caramel accents. |
| `azure` | Azure | light | A crisp, futuristic blue with a cool cyan glow. |
| `emerald` | Emerald | light | Fresh and modern, with deep emerald and mint accents. |

### The original problem

The workspace was **dark-only**. Colour was written directly into
`static/css/app.css` as raw `rgba()` and hex literals — dark navy panel
backgrounds, near-white text, dark borders and dark shadows — and the document had
no theme attribute at all. There was no way to switch themes, and a naive runtime
toggle would have shown a flash of dark before a light theme was applied on load.

### The fix

1. **Tokenise the colour.** Every surface, text, border and shadow colour was
   moved into CSS custom properties. `:root` holds the dark values (and
   `color-scheme: dark`); a `[data-theme="light"|"cream"|"azure"|"emerald"]` block
   overrides the same tokens with its palette (and `color-scheme: light`). Around
   250 raw literals were replaced with tokens; the few intentional literals (brand
   course colours, the theme `<meta>`) were left as-is. The `--border` and
   `--border-strong` tokens are part of every palette — losing them collapses every
   panel outline, so a test guards them.
2. **Resolve before paint.** `templates/partials/theme_boot.html` is a tiny inline
   script included in the `<head>` of every shell (`base.html`, `base_auth.html`,
   `500.html` and `notifications/offline.html`). It reads the browser copy of the
   appearance (`localStorage["academicHubTheme"]`, which is authoritative for
   rendering), falls back to the account value (`theme_preference`), then to dark,
   and sets `data-theme` (the appearance id), `data-theme-mode` (its light/dark
   family) and `data-theme-preference` on `<html>`, and updates the `theme-color`
   meta — all before the first paint, so there is no flash.
3. **Two ways to switch.** A topbar button (`data-theme-toggle`) flips between the
   two **families**: any light-family appearance switches to `dark`, and `dark`
   switches to `light`. It persists to both the browser and the account through the
   JSON endpoint. The Settings → Appearance page shows five swatch cards; selecting
   one previews it live and the choice is committed on submit.
4. **A retired value.** `system` is no longer offered, so the appearance picker
   lists exactly five options. A legacy `system` value (or any unknown value) is
   normalised — by the pre-paint script and the toggle logic — to a concrete
   palette, and migration `0003` rewrites stored `system` rows to `dark`.
5. **Everything responds.** Because every component reads the tokens, the
   timetable, calendar, planner, journal, notifications, analytics, backup, tasks
   and settings pages all switch together. The `color-scheme` meta advertises both
   families (`dark light`) so native controls match.

Palette highlights: dark `--bg #070b12`, `--panel #101a27`, `--accent #8b9cff`;
light `--bg #f3f5fa`, `--panel #ffffff`, `--accent #4f46e5`; cream
`--bg #faf6ef`, `--accent #8a5a2b`; azure `--bg #eef4ff`, `--accent #2563eb`;
emerald `--bg #f0f7f2`, `--accent #047857`. Each palette also defines
`--surface-rgb`, `--raised-rgb`, `--overlay` and the accent/status channel tokens
used inside `rgba()`, so translucent surfaces and shadows follow the theme too.

---

## 6. Workspace shell polish

A follow-up pass on the signed-in shell (`templates/base.html`,
`templates/partials/sidebar.html`, `static/css/app.css`, `static/js/app.js`) makes
the workspace comfortable on every screen and gives it a modern type voice. No
model, view or route from earlier in the phase changed.

### Labelled sidebar, collapsible rail

- The sidebar is a readable **268 px labelled panel** on a fresh load at every
  width. `.brand__text`, `.nav-link__label`, `.nav-label`, `.user-card__meta` and
  the version note are all visible; every link also carries an `aria-label`.
- On screens **≥ 1024 px** the topbar button toggles `body.nav-collapsed`, which
  narrows the sidebar to a **78 px icon rail** (`--sidebar-rail`) and stacks the
  user card. The choice is deliberately not persisted, so each fresh load starts
  labelled. Width, `margin-left`, padding, gaps and opacity all animate with an
  eased curve.
- `.sidebar__nav` stays a scrollable column (`min-height:0; overflow-y:auto;
  overflow-x:hidden`) so a long list never pushes the user card off-screen.

### Contextual tooltips

- Icon-only controls (`brand`, nav links, avatar, sign-out button) carry a
  `data-tooltip` name. `app.js` appends **one** `.rail-tooltip` bubble to `<body>`
  and positions it in script space (`position: fixed`) beside the hovered or
  focused control, clamped to the viewport. It shows on `pointerenter` and
  `focus`, hides on `pointerleave`, `blur` or `Escape`, and repositions on scroll
  and resize.
- `hasVisibleLabel()` suppresses the bubble when the destination name is already
  readable, so tooltips only name controls that genuinely show just an icon.
- Script positioning was chosen deliberately: CSS `::after` tooltips clip because
  the scrollable rail forces `overflow-x` to compute as `auto`.

### Responsive behaviour

- **≥ 1024 px** — the labelled panel is fixed at `--sidebar-width` (268 px) and
  `.app-main` carries a matching `margin-left`. The topbar button is always
  available and switches to "Expand navigation" when the rail is collapsed.
- **< 1024 px** — the labelled panel becomes an off-canvas drawer
  (`transform: translateX(-102%)`, `width: min(88vw, 300px)`), toggled by the same
  button, with a scrim, focus trapping and `inert` handling. It closes
  automatically when the viewport grows back past the breakpoint, and the
  collapse rules never apply here.
- **≤ 420 px** — a small-phone block tightens the topbar, page padding, welcome
  panel and footer.
- **No JavaScript** — the sidebar is labelled already; the small `<noscript>`
  rule just makes it static and full-width below 1024 px.

### Typography and footer

- Body copy uses `--font-sans` (**Segoe UI Variable Text**, falling back to Segoe
  UI/Inter/system UI) with `line-height: 1.6`, `-webkit-font-smoothing:
  antialiased` and `-moz-osx-font-smoothing: grayscale`.
- Headings use `--font-display` (**Segoe UI Variable Display**) with
  `text-wrap: balance`; paragraphs use `text-wrap: pretty`; `html` enables
  `font-optical-sizing: auto`.
- The footer now reads **`coded with love ♥ Encom 2026`**. The heart is the text
  glyph `♥` (U+2665, not an emoji) styled `.app-footer__heart` in a **concrete
  grey** (`--concrete: #a9a9a3`), followed by a "Built for focused study · v…"
  build note.

### Health probe alias

`/health` was added as a bare, no-slash alias of the existing `healthz` view
(`notifications/urls.py`), so an external uptime monitor gets a plain `200 ok`
with no `APPEND_SLASH` redirect and stops logging 404s. `/healthz/` is unchanged.

---

## 7. Integration with Phases 1–6

- **Dashboard** — new "Tasks and projects" panels: open / overdue / due-today /
  completed stat cards and an attention list, all from `tasks.services`.
- **Global search** (`dashboard/search.py`) — two new groups, **Tasks** (`Task`) and
  **Projects** (`Project`). The old journal-backed group is now labelled
  **Personal Tasks** (key `personal_tasks`) so the dedicated tasks and the journal
  activities of type `personal_task` are never confused.
- **Academic calendar** (`academics/views.py`) — task deadlines are read from the
  `Task` model through `tasks_due_between` and shown alongside events; they are
  **never copied** into `AcademicEvent`. A 30-day upcoming-deadline list is added to
  the calendar context. Task deadlines are hidden when an event `type` filter is
  active.
- **Notifications** (`notifications/scheduling.py`) — `_task_candidates` turns open,
  dated tasks into reminders. It reuses the existing **Personal task reminders**
  toggle and `personal_task_lead_minutes` (no new preference), fires at the deadline
  time minus the lead, or at 08:00 when no time is set, with a unique
  `task-deadline:<pk>` dedupe key. The morning briefing counts tasks due that day
  and the evening review counts open tasks.
- **Notification defaults** (`notifications/models.py`) — `NotificationPreference.for_user`
  seeds a new row's timezone and study lead time from the academic preferences.
- **Analytics** (`analytics/services.py`) — `completion_metrics` contributes a
  **Task throughput** panel (completed, created, deadlines in window, open in
  window, overdue, active/completed projects) and a headline "tasks done" figure.
- **Accounts** (`accounts/views.py`) — `AcademicLoginView.get_success_url` honours
  the landing-page preference.
- **Navigation** (`dashboard/navigation.py`) — **Tasks and Projects** and
  **Settings** are now live, so every sidebar destination is live and the
  placeholder registry (`MODULES`) is empty. The placeholder machinery is retained
  for future use.

No Phase 1–6 model was modified, and no Phase 1–6 feature was rewritten.

---

## 8. Routes

| URL | Name | Status |
| --- | ---- | ------ |
| `/tasks/` | Task dashboard and list (`?q=&status=&priority=&due=&project=&course=`) | **Live** |
| `/tasks/add/` | New task | **Live** |
| `/tasks/<pk>/` | Task detail, subtasks and history | **Live** |
| `/tasks/<pk>/edit/` | Edit a task | **Live** |
| `/tasks/<pk>/delete/` | Delete a task (confirm, POST) | **Live** |
| `/tasks/<pk>/status/<status>/` | Change status (POST only) | **Live** |
| `/tasks/<pk>/subtasks/add/` | Add a subtask (POST only) | **Live** |
| `/projects/` | Project list (`?q=&status=&archived=1`) | **Live** |
| `/projects/add/` | New project | **Live** |
| `/projects/<pk>/` | Project detail and board | **Live** |
| `/projects/<pk>/edit/` | Edit a project | **Live** |
| `/projects/<pk>/archive/` | Archive / restore (POST only) | **Live** |
| `/projects/<pk>/delete/` | Delete a project (confirm, POST) | **Live** |
| `/settings/` | Profile | **Live** |
| `/settings/appearance/` | Appearance picker (five palettes) | **Live** |
| `/settings/theme/` | Theme JSON endpoint (POST only) | **Live** |
| `/settings/notifications/` | Notification summary | **Live** |
| `/settings/academic/` | Academic defaults | **Live** |
| `/settings/application/` | Application preferences | **Live** |
| `/settings/password/` | Change password | **Live** |

All of these require authentication. Every sidebar destination is now live; the
`MODULES` registry is empty.

---

## 9. Quality, security and access control

- **Access control.** Every task, project and settings view is protected with
  `login_required` and tested for it; anonymous requests redirect to
  `/login/?next=…`.
- **POST-only mutations.** Task status, subtask creation, project archive and the
  theme endpoint are POST-only. Delete actions use a confirmation page and are
  POST-only. All are CSRF-protected.
- **Input validation.** Task and project validation is enforced in `clean()` as
  well as the form. Filters are validated against the choice sets and fall back to
  safe defaults; the theme endpoint rejects unknown values.
- **Safe redirects.** Status actions and project archive use
  `url_has_allowed_host_and_scheme` before honouring a `next` parameter.
- **No accidental writes on read.** `UserPreference.get_for_user` and the theme
  context processor never create a row while rendering.
- **Accessibility.** The new pages reuse the shared skip link, landmarks, labelled
  controls and single-column responsive layout; the theme toggle carries a live
  `aria-label` / `aria-pressed` and icon-only controls are labelled.
- **Performance.** Summaries are a small number of aggregate queries over indexed
  fields; the task list is `select_related`-joined. Nothing is cached.

---

## 10. Design

The new pages reuse the established components — panels, stat cards, state and
priority chips, tables, forms and confirmation panels — so they look native to the
workspace in every appearance. New CSS is appended to `static/css/app.css` under a
marked Phase 7 section and is written entirely against the theme tokens. The
topbar theme toggle reuses the icon-button style, swapping a sun and a moon glyph
based on `[data-theme-mode]`. The Appearance page renders each palette as a
`.theme-card` with four swatches and a live preview. New icons (`tasks`, `target`,
`settings`, `sun`, `moon`, `check`) were added to the SVG sprite. Everything
remains responsive down to a single column and works without JavaScript (the theme
falls back to the account value, then to dark).

---

## 11. Testing

New Phase 7 tests live in `tasks/tests/`, `preferences/tests/` and
`notifications/tests/test_task_scheduling.py`, with updates to `dashboard/tests.py`
and `accounts/tests.py`.

- **Tasks (77)** — model behaviour (whitespace collapsing, defaults, derived
  progress excluding cancelled tasks, outstanding/overdue counts, next deadline,
  date validation, completion timestamping, one-level subtask nesting, due-state
  transitions, cascade behaviour, `SET_NULL` for project and course); the read-only
  summaries; and view tests covering access control, task CRUD, status transitions
  (including refused and no-op moves), subtasks, filters (status, priority, due,
  project, search, completed-visibility preference) and project CRUD, archiving,
  board grouping, progress and the keep-tasks-on-delete rule.
- **Settings (54)** — `UserPreference` creation and defaults, `get_for_user`
  behaviour, theme/landing helpers (including the appearance → family map),
  academic defaults seeding a new notification preference, `ProfileForm`
  email-clash handling; and views covering login protection, profile update,
  appearance save (light and a colour appearance) and invalid-theme rejection, the
  theme JSON endpoint (valid, colour appearance, retired `system`, unknown and
  malformed), academic defaults, application preferences and the sign-in landing
  preference, the notification summary, and password change (success and
  wrong-current-password).
- **Themes (part of the 54)** — every shell ships the pre-paint script, the account
  preference is the script's fallback, the default fallback is `dark`, the script
  sets `data-theme-mode`, the `color-scheme` meta offers both families, the quick
  toggle is present and wired to the endpoint, and the stylesheet defines all five
  palettes (each overriding the core tokens), the `--border`/`--border-strong`
  tokens, and no hardcoded dark surfaces.
- **Task reminders (10)** — dated and timed tasks firing at the right moment,
  configurable lead time, completed/cancelled/undated/out-of-window tasks ignored,
  the personal-task toggle disabling reminders, inclusion in
  `collect_candidates`, and the morning/evening briefing counts.
- **Shell polish (7)** — the bare `/health` alias returns `200 ok` with no
  redirect (`notifications/tests/test_views.py`); the sidebar renders visible
  labels and the topbar toggle, icon-only controls expose `data-tooltip` names,
  no "Phase 7" or "Local-first" text is rendered, and the footer shows the
  `coded with love ♥ Encom 2026` credit with the concrete-grey
  `.app-footer__heart` style (`dashboard/tests.py`, `accounts/tests.py`).

The complete suite is **590 tests**, all passing on Django 6.1.3 and Python 3.15.2.
One weekend-only academic test is skipped when today is not a weekend.

---

## 12. Verification performed

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py test
```

Results:

- `check`: no issues.
- `makemigrations --check`: no changes detected.
- `migrate`: `tasks/0001_initial`, `preferences/0001_initial`,
  `preferences/0002_alter_userpreference_default_timezone` and
  `preferences/0003_alter_userpreference_theme` applied.
- `test`: **590 tests, OK** (1 weekend-only test skipped).

The shell polish was verified in a live browser: `/health` and `/healthz/` each
return `200 ok`; the sidebar starts labelled at every width; the topbar button
toggles `body.nav-collapsed` on wide screens to a 78 px rail and opens the
labelled drawer below 1024 px (`nav-open`, `transform: none`); tooltips appear
only for icon-only controls (for example the sign-out button) and stay hidden
while labels are readable; and the footer heart computes to
`rgb(169, 169, 163)` (concrete grey).

An authenticated smoke test against the development database confirmed every new
page returns `200`: the task dashboard, new-task form, task detail/edit/delete, a
subtask detail, the project list, new-project form, project detail/edit/delete,
all six settings pages, and the dashboard, search, calendar and analytics pages
that consume the new data. Temporary smoke-test records were deleted afterwards.

The five appearances and the topbar toggle were exercised in a live browser: each
of Dark, Light, Cream, Azure and Emerald applies a distinct `body` background and
border colour, the Appearance picker renders five swatch cards, saving a colour
appearance persists it to the account, and the topbar toggle flips between the
light and dark families and survives a full reload.

**Real Web Push delivery was still not verified in this environment** (carried over
from Phase 5): it needs a server reachable over HTTPS (or `localhost`), a browser
that has granted permission and created a subscription, and configured VAPID keys.

---

## 13. Known limitations and boundaries

- **Subtasks are one level deep.** A subtask cannot itself have subtasks; the model
  and the views both enforce this.
- **Task reminders reuse the personal-task preference.** There is no separate
  "task reminder" toggle — the existing **Personal task reminders** switch and lead
  time govern both journal personal tasks and dedicated tasks.
- **Progress counts tasks, not effort.** A project's percentage is completed tasks
  over non-cancelled tasks; a single large task and a single small task count the
  same.
- **Theme rendering is browser-resolved.** The stored value is one of the five
  appearance ids; the concrete palette is applied in the browser. The browser copy
  (`localStorage`) is authoritative for rendering so there is no flash, with the
  account value as the fallback. With JavaScript disabled, the pre-paint script
  still runs (it is inline), so the theme is correct without `app.js`; the toggle
  and live preview simply do nothing.
- **The topbar toggle switches families, not palettes.** It flips light↔dark
  (any light-family appearance → `dark`, and back to `light`); the three colour
  combinations are chosen on the Appearance page.
- **The notification section is a summary.** Editing reminder settings still
  happens on the existing `/notifications/preferences/` page, to keep categories,
  timing, briefings, quiet hours and devices in one place.
- **Single shared workspace.** Tasks and projects are workspace-wide, like the rest
  of the app; only `UserPreference` (and `DailyReview`) are per user.
- **The rail tooltips need JavaScript.** Without `app.js` the sidebar becomes a
  full 264 px labelled panel instead (the `<noscript>` stylesheet), so the labels
  are always available one way or the other; there is no tooltip-only dead end.
- **The rail is icon-only by design.** Destination names appear on hover, on
  keyboard focus, through `aria-label` and in the no-JS labelled panel — the rail
  itself is deliberately narrow so the content gets the width.
- **No dedicated Tasks duplication of other records.** Tasks are separate from
  `AcademicEvent`, `StudySession` and `Activity`; they are linked by *reference*
  where useful (calendar, search, reminders) but never copied.

These boundaries are intentional and can be extended later without changing the
Phase 1–6 models.
