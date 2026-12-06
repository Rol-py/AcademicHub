# Academic Hub

A calm, private personal-management workspace for one student. Academic Hub keeps
the university timetable, personal study planning, workouts, goals, ideas and money
in one place, with a curved left-hand navigation dock, light/dark appearance and
installable PWA support.

The backend is **Django + Django REST Framework** backed by **SQLite**. The frontend
is a **React 19** single-page app built with **Vite**. Records are private to the
signed-in user; the app is designed for a personal deployment.

---

## What's inside

Seven destinations live in the curved left dock:

| Destination | What it does |
| ----------- | ------------ |
| **Overview** | A single dashboard: academic progress, workout consistency, goal completion, a money summary, recent activity and outstanding tasks. A graph selector switches between separate metrics. |
| **Academics** | The official weekly university timetable (kept separate from study planning), a personal study planner with multi-subject sessions and completion timestamps, and semester cards that open a Google Drive folder. |
| **Workout Track** | A year/month calendar. Click any day to record completed/missed/rest, add timed activities and notes, and review history and consistency statistics. |
| **Personal Goals** | Title, description, category, start/target dates and desired outcome. Completing a goal preserves the exact completion timestamp and an append-only status history. |
| **Ideas** | A lightweight capture list. Any idea can be turned into a goal in one step while keeping its own record and a link to the goal it became. |
| **Money Track** | Opening balance, income and expenses in Tanzanian shillings (TSh), with descriptions, categories and dates. Balance = opening balance + income − expenses. Includes history, a category breakdown and monthly graphs. No bank connections. |
| **Settings** | Appearance (light/dark and six accent colours), notification preferences and push permission, plus basic persisted preferences. |

A one-time install invitation appears after the person has explored a few sections;
it is not shown again once dismissed.

---

## Stack

| Layer | Choice |
| ----- | ------ |
| Language | Python 3.15.2 |
| Framework | Django 6.1.3 |
| API | Django REST Framework 3.18.3 |
| Database | SQLite (`db.sqlite3`, local only) |
| Frontend | React 19.1, Vite 7, hand-written CSS and inline SVG icons/charts |
| Auth | DRF token authentication (token kept in browser `localStorage`) |
| PWA | Web app manifest, root-scope service worker, install prompt |
| Web Push | Standards-based VAPID via `pywebpush` |
| Images | Pillow (PWA icon generation) |
| Legacy import | `openpyxl` (one-off `.xlsx` reading) |

### Python 3.15 note

Django **6.1.3** is the first release with official Python 3.15 support, so
`requirements.txt` pins that exact version. Do not downgrade Django on this
interpreter; use Python 3.14/3.13 in a separate environment if you ever need an
older series.

---

## Quick start (Windows PowerShell)

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# If activation is blocked by execution policy, call the interpreter directly:
# .\.venv\Scripts\python.exe manage.py <command>

# 2. Install Python dependencies
python -m pip install -r requirements.txt

# 3. Create your local environment file
Copy-Item .env.example .env
#    Replace DJANGO_SECRET_KEY with a long random value:
#    python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"

# 4. Prepare the database
python manage.py migrate

# 5. Create your login account (or use the provisioned dev account below)
python manage.py createsuperuser

# 6. Build the React app into static/app/
cd frontend
npm install
npm run build
cd ..

# 7. Run the server
python manage.py runserver
```

Open <http://127.0.0.1:8000/> and sign in.

> **Local development account:** this machine was provisioned with a superuser
> named `admin`. The password is stored in `.dev-credentials` (git-ignored).
> Change it with `python manage.py changepassword admin`.

### Frontend development

For live frontend work, run Django and Vite side by side. Vite proxies `/api`,
`/manifest.webmanifest`, `/sw.js` and `/static` to Django on port 8000.

```powershell
# Terminal 1 — backend
.\.venv\Scripts\python.exe manage.py runserver

# Terminal 2 — frontend dev server on http://127.0.0.1:5173
cd frontend
npm run dev
```

> **Build workaround (required on this machine).** Windows Application Control
> blocks Rollup's native `.node` binary, so `frontend/package.json` maps Rollup to
> its WebAssembly build:
>
> ```json
> "overrides": { "rollup": "npm:@rollup/wasm-node@4.70.0" }
> ```
>
> Keep this override. Do not switch back to native Rollup on this machine.

Production builds land in `static/app/` (`index.html`, `sw.js`, icons and hashed
`assets/`). Django's catch-all route serves that built shell for every non-API
path.

---

## Environment variables

Configuration is read from the process environment, optionally seeded from `.env`.
Real environment variables take precedence.

| Variable | Default | Purpose |
| -------- | ------- | ------- |
| `DJANGO_SECRET_KEY` | **required** | Cryptographic signing key |
| `DJANGO_DEBUG` | `False` | Development mode |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1]` | Comma-separated host allow-list |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | empty | Comma-separated trusted origins |
| `DJANGO_TIME_ZONE` | `Africa/Dar_es_Salaam` | Display and reminder timezone |
| `DJANGO_ALLOW_REGISTRATION` | `True` | Allow account creation from the sign-in screen |
| `DJANGO_SECURE_SSL_REDIRECT` | `False` | Production HTTPS redirect |
| `DJANGO_SECURE_HSTS_SECONDS` | `0` | Production HSTS lifetime |
| `VAPID_PUBLIC_KEY` | empty | Web Push public VAPID key (shared with browsers) |
| `VAPID_PRIVATE_KEY` | empty | Web Push private VAPID key (**keep secret**) |
| `VAPID_ADMIN_EMAIL` | `admin@example.com` | Contact address for push services |
| `VAPID_SUBJECT` | `mailto:VAPID_ADMIN_EMAIL` | Contact subject sent to push services |
| `NOTIFICATION_PUSH_TTL` | `3600` | Push message time-to-live (seconds) |
| `NOTIFICATION_PUSH_TIMEOUT` | `10` | Push request timeout (seconds) |
| `NOTIFICATION_LOOKAHEAD_HOURS` | `26` | How far ahead the scheduler looks |
| `NOTIFICATION_GRACE_HOURS` | `2` | How far back the scheduler still creates reminders |
| `NOTIFICATION_MAX_ATTEMPTS` | `3` | Delivery attempts before a reminder is marked failed |
| `NOTIFICATION_LOG_LEVEL` | `INFO` | Log level for notification loggers |

Generate a VAPID pair once per deployment and keep the private key in `.env`:

```powershell
python -c "from py_vapid import Vapid; v=Vapid(); v.generate_keys(); print('public :', v.public_key); print('private:', v.private_key)"
```

While the keys are blank the app still records reminders, but it reports that push
is not configured instead of pretending a notification was sent.

To reach the development server from another device on your network, bind it to
`0.0.0.0:8000` and add this machine's LAN address to `DJANGO_ALLOWED_HOSTS`.
`.env` and `.dev-credentials` are git-ignored; never commit either file.

---

## Project layout

```
ACADEMIC_HUB/
├── manage.py
├── requirements.txt
├── .env.example              # documented template, safe to commit
├── .env                      # local secrets, git-ignored
├── .dev-credentials          # local dev login, git-ignored
├── config/
│   ├── settings.py           # env-driven settings
│   ├── env.py                # tiny .env loader (no extra dependency)
│   ├── urls.py               # API + PWA + app-shell routing
│   ├── wsgi.py
│   └── asgi.py
├── hub/                      # the whole redesigned product
│   ├── models.py             # courses, timetable, study, workouts, goals, ideas, money, tasks, settings, push
│   ├── serializers.py        # validation and ownership rules
│   ├── views.py              # viewsets, auth, overview, money summary, settings, push endpoints
│   ├── urls.py               # DRF router + custom endpoints
│   ├── scheduling.py         # reminder candidates and idempotent delivery
│   ├── push.py               # Web Push transport (pywebpush)
│   ├── pwa.py                # manifest, service worker, app shell, health probe
│   ├── admin.py
│   ├── tests.py              # API tests
│   ├── migrations/
│   └── management/commands/
│       ├── import_legacy.py          # one-off import from the old schema
│       └── run_notification_scheduler.py
├── frontend/                 # React + Vite source
│   ├── package.json          # includes the Rollup WASM override
│   ├── vite.config.js        # dev proxy; build output → ../static/app
│   ├── index.html
│   ├── public/sw.js          # service worker copied into the build
│   └── src/
│       ├── main.jsx          # theme boot + service-worker registration
│       ├── App.jsx           # hash routing, dock, install prompt, reminder heartbeat
│       ├── auth.jsx          # token auth context and theme application
│       ├── api.js            # fetch wrapper with the auth token
│       ├── Dock.jsx          # curved left navigation dock
│       ├── Overview.jsx / Academics.jsx / Workout.jsx
│       ├── Goals.jsx / Ideas.jsx / Money.jsx / Settings.jsx
│       ├── InstallPrompt.jsx / install.js
│       ├── push.js           # subscription sync
│       ├── ui.jsx            # modals, fields, toasts, confirms, stat cards
│       ├── charts.jsx        # custom SVG charts
│       ├── icons.jsx         # inline SVG icon set
│       ├── constants.js      # choice lists matching the models
│       ├── hooks.js          # useResource and media queries
│       ├── utils.js          # dates, money, duration helpers
│       └── styles.css        # design tokens, themes, responsive layouts
├── static/app/               # built React output served by Django
├── accounts/ academics/ planner/ journal/ notifications/
├── analytics/ backup/ tasks/ preferences/   # retired legacy apps — not installed
└── templates/ static/css/ static/js/ ...    # legacy assets, left untouched
```

The old Django apps are no longer in `INSTALLED_APPS`; their files and database
tables are kept so no historical data is lost. All new behaviour lives in `hub`.

---

## API

Authentication uses DRF token authentication. Send
`Authorization: Token <token>` on every request except sign-in and registration.

All API routes are under `/api`. Data is scoped to the requesting user.

### Authentication and summary

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `POST` | `/api/auth/register/` | Create an account (when registration is allowed) |
| `POST` | `/api/auth/login/` | Exchange credentials for a token |
| `GET` | `/api/auth/me/` | Current user and settings |
| `POST` | `/api/auth/logout/` | Invalidate the current token |
| `GET` | `/api/overview/` | Dashboard aggregation |
| `GET`/`PATCH` | `/api/settings/` | Appearance and notification preferences |

### Resources (DRF viewsets)

| Method(s) | Path | Notes |
| --------- | ---- | ----- |
| `GET/POST/PATCH/DELETE` | `/api/academics/courses/` | Subjects |
| `GET/POST/PATCH/DELETE` | `/api/academics/timetable/` | Official weekly classes |
| `GET/POST/PATCH/DELETE` | `/api/academics/study-sessions/` | Personal study planner |
| `GET/POST/PATCH/DELETE` | `/api/academics/materials/` | Semester Drive folders |
| `GET/POST/PATCH/DELETE` | `/api/workouts/` | Workout days (idempotent per user/date) |
| `GET/POST/PATCH/DELETE` | `/api/workouts/activities/` | Activities on a workout day |
| `GET/POST/PATCH/DELETE` | `/api/goals/` | Goals |
| `GET/POST/PATCH/DELETE` | `/api/ideas/` | Ideas |
| `GET/POST/PATCH/DELETE` | `/api/money/transactions/` | Income and expenses |
| `GET/POST/PATCH/DELETE` | `/api/tasks/` | Outstanding tasks |

### Status actions and totals

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `POST` | `/api/academics/study-sessions/{id}/complete/` | Mark complete (stamps `completed_at`) |
| `POST` | `/api/academics/study-sessions/{id}/miss/` | Mark missed |
| `POST` | `/api/academics/study-sessions/{id}/reopen/` | Reopen as planned |
| `POST` | `/api/goals/{id}/complete/` | Complete a goal and record history |
| `POST` | `/api/goals/{id}/reopen/` | Reopen a goal |
| `POST` | `/api/ideas/{id}/convert/` | Create a goal from an idea |
| `GET`/`PATCH` | `/api/money/profile/` | Opening balance |
| `GET` | `/api/money/summary/` | Balance, totals and category breakdown |

### Notifications and PWA

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `GET` | `/api/notifications/config/` | Public VAPID key and capability state |
| `POST` | `/api/notifications/subscribe/` | Register a browser push subscription |
| `POST` | `/api/notifications/unsubscribe/` | Deactivate a subscription |
| `POST` | `/api/notifications/test/` | Send an immediate test push |
| `GET` | `/api/notifications/status/` | Configured state and active device count |
| `POST` | `/api/notifications/check/` | Evaluate due reminders (called by the open app) |
| `GET` | `/manifest.webmanifest` | Web app manifest |
| `GET` | `/sw.js` | Root-scope service worker |
| `GET` | `/healthz/` | Readiness probe (`ok`, plain text) |

The manifest, service worker, health probe and built app shell are public so the
browser can reach them before a session exists. Every other route is protected by
token authentication.

---

## PWA and Web Push

### Installable app

`hub/pwa.py` serves the manifest, a root-scope service worker and the built React
shell. The build ships `192×192`, `512×512` and `512×512 maskable` icons plus an
Apple touch icon and favicon. In Chrome or Edge (Windows/Android) the browser can
install the app; the installed window opens standalone at `/`.

The install invitation is contextual and shown **once**: it waits until at least
three distinct destinations have been visited, then appears after a short delay.
Dismissing it stores `install_prompt_dismissed` on the user's settings so it never
nags again. On iOS, where `beforeinstallprompt` is unavailable, the dialog explains
the Safari "Add to Home Screen" step.

### Notifications are real system notifications

There is no in-app notification feed. Reminders are delivered through the Web Push
API and appear as operating-system notifications, including on Android. Granting
browser permission alone does nothing: the server-side scheduler must also run.

The scheduler (`hub/scheduling.py`) is idempotent — every candidate has a stable
dedupe key recorded in `NotificationLog`, so running it often never duplicates a
reminder. It covers study-session start/end, lecture/tutorial reminders, outstanding
tasks and a daily workout reminder. A 404/410 from a push service deactivates the
expired device automatically. The open app also asks the server to evaluate due
reminders every five minutes while the tab is visible, as a convenience.

Run it from cron/Task Scheduler, or keep it running in a loop:

```powershell
# One pass
.\.venv\Scripts\python.exe manage.py run_notification_scheduler

# Continuous, every 60 seconds
.\.venv\Scripts\python.exe manage.py run_notification_scheduler --loop --interval 60

# Limit to one account
.\.venv\Scripts\python.exe manage.py run_notification_scheduler --user admin
```

Real delivery requires a running server, a running scheduler, HTTPS (or
`localhost`) and configured VAPID keys.

---

## Appearance

The app supports a light and dark mode plus six accent colours (Indigo, Teal,
Emerald, Amber, Rose, Violet). Theme state lives in CSS custom properties on the
`<html>` element (`data-theme` and `data-accent`).

- The last known theme and accent are applied from `localStorage` before React
  paints, so there is no flash of the wrong colours.
- The Settings page previews changes and saves them to the user's account.
- The top-bar button flips between light and dark and persists the choice.
- A legacy `azure` value is normalised to light with an indigo accent.

Frontend storage keys: `hub-token` (auth), `hub-theme`, `hub-accent` and
`hub-visited` (install-progress tracking).

---

## Legacy data import

The previous Academic Hub stored a real timetable and semester folders. The
one-off import reads those old tables directly, so the retired apps never need to
be reinstalled. It is idempotent and safe to run again:

```powershell
.\.venv\Scripts\python.exe manage.py import_legacy --username admin
```

It copies courses, the official timetable, Google Drive material cards, completed
study history and appearance preferences into the new `hub` models. Records that
already exist are skipped.

---

## Common commands

```powershell
# Run the development server
.\.venv\Scripts\python.exe manage.py runserver

# System checks
.\.venv\Scripts\python.exe manage.py check

# Confirm there are no unapplied model changes
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run

# Apply migrations
.\.venv\Scripts\python.exe manage.py migrate

# Run the test suite
.\.venv\Scripts\python.exe manage.py test

# Collect static files (for a future production deploy)
.\.venv\Scripts\python.exe manage.py collectstatic --noinput

# Build the frontend (from frontend/)
cmd /c npm run build

# Create and deliver due reminders (one pass)
.\.venv\Scripts\python.exe manage.py run_notification_scheduler
```

---

## Testing

The API suite lives in `hub/tests.py` and runs against DRF's `APITestCase`. It
covers:

- authentication, token login/logout, registration and access control;
- per-user ownership isolation across every resource;
- CRUD and status actions for courses, timetable, study sessions, workouts,
  goals, ideas and transactions;
- workout idempotency per user/date and activity totals;
- goal completion timestamps and append-only status history;
- idea-to-goal conversion;
- money summary maths and category breakdown;
- tasks and overview aggregation;
- settings persistence and theme/accent validation;
- notification endpoints with Web Push delivery mocked.

```powershell
.\.venv\Scripts\python.exe manage.py test hub
```

---

## Notes on scope

- The app records only what the person enters. It uses no bank integrations, no
  external APIs and no paid services.
- Money is displayed in Tanzanian shillings (TSh) and never leaves the server.
- The official timetable and the personal study planner are deliberately separate
  records with separate status lifecycles.
- Records are preserved: completed and missed workouts, completed goals and
  converted ideas remain visible with their timestamps and history.
- Unspecified features are intentionally absent; the surface stays small and calm.
