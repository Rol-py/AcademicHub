# Phase 1 — Foundation: implementation record

- **Date completed:** 14 November 2026
- **Environment:** Windows, Python 3.15.2, Django 6.1.3, SQLite
- **Status:** Complete — awaiting approval before Phase 2

---

## 1. Inputs and scope

The brief asked for a Django project with SQLite, login/logout, a professional
dark dashboard, a responsive sidebar covering nine destinations, reusable
templates and static assets, responsive desktop/mobile layouts, initial tests and
documentation.

> **Note on project documents:** `MASTER_PROJECT_CONTEXT.md`, `README.md` and
> `prompts/PHASE_01_FOUNDATION.md` were requested before coding, but the project
> folder was empty on arrival — none of the three files existed. Phase 1 was
> therefore implemented directly from the Phase 1 brief. `README.md` has been
> written; the master context and phase prompt should be restored before Phase 2
> so later work can be checked against them.

Only Phase 1 was implemented. No timetable, calendar, planner, notebook,
capture, task, analytics or settings functionality was added.

### Python 3.15 compatibility

Django's installation FAQ lists Python 3.15 as supported from **Django 6.1.3**
onward. Earlier Django 6.1 patches, Django 6.0 and Django 5.2 do not support
Python 3.15. The project therefore pins `Django==6.1.3`; no system Python changes
were made.

---

## 2. What was delivered

### Project foundation

- `config/` project package with environment-driven settings, WSGI and ASGI entry
  points, and root URL routing.
- SQLite database at `db.sqlite3`, created through Django migrations.
- A dependency-free `.env` loader (`config/env.py`) so no extra package is
  required to keep secrets out of source control.
- `requirements.txt`, `.gitignore` and `.env.example`.
- Django admin enabled for staff accounts.

### Authentication

- Sign-in page using a styled `AuthenticationForm` and Django's `LoginView`.
- POST-only sign-out using `LogoutView`, with CSRF protection.
- `login_required` on the dashboard and every module route.
- `next` parameter support, authenticated-user redirect away from `/login/`,
  success and sign-out messages, and a show/hide password control.

### Dashboard and workspace shell

- Split-screen dark sign-in experience with brand panel and form card.
- Fixed sidebar with brand, nine destinations, active-state indicators and
  "Soon" badges for every unavailable module.
- Sticky translucent top bar with page context, date and phase badge.
- Mobile drawer with scrim, `aria-expanded`, Escape-to-close, focus trapping and
  an `inert` off-canvas state; desktop layout is unchanged without JavaScript.
- Dashboard welcome area, four "at a glance" preview cards, next-up empty state,
  Phase 1 build checklist and an eight-card module explorer.
- Reusable coming-soon page with breadcrumb, roadmap status, back action and an
  illustrative skeleton preview.
- Responsive breakpoints at 1180 px, 1023 px, 720 px and 560 px; reduced-motion
  support; visible focus styles; skip links.

### Static assets

- `static/css/app.css` — hand-written design system using CSS custom properties.
- `static/js/app.js` — vanilla JavaScript enhancements only.
- `static/img/icons.svg` — one SVG symbol sprite for all interface icons.
- `static/img/favicon.svg`.
- No external fonts, CDNs, frameworks or paid services.

---

## 3. Navigation registry

`dashboard/navigation.py` is the single source of truth for the sidebar:

| Order | Label              | Slug        | Phase 1 state |
| ----- | ------------------ | ----------- | ------------- |
| 1     | Dashboard          | `dashboard` | Live          |
| 2     | My Timetable       | `timetable` | Coming soon   |
| 3     | Academic Calendar  | `calendar`  | Coming soon   |
| 4     | Study Planner      | `planner`   | Coming soon   |
| 5     | CR Notebook        | `notebook`  | Coming soon   |
| 6     | Quick Capture      | `capture`   | Coming soon   |
| 7     | Tasks and Projects | `tasks`     | Coming soon   |
| 8     | Analytics          | `analytics` | Coming soon   |
| 9     | Settings           | `settings`  | Coming soon   |

Each entry owns its label, icon name, URL name, description and availability.
The context processor resolves URLs and marks the active item; templates never
hard-code the sidebar. Placeholder URLs are generated from the same registry, so
a destination cannot appear in navigation without a working route.

---

## 4. Data model and migrations

Phase 1 adds **no custom database models**. Authentication uses Django's built-in
`User`, `Group` and `Permission` models. All migrations from `auth`,
`contenttypes`, `sessions` and `admin` are applied.

Rationale: the brief only requires login/logout. Introducing a custom
`AUTH_USER_MODEL` at this stage would add risk without a defined profile schema.
If later settings work needs extra fields, the recommended path is a `Profile`
model with a one-to-one relation to `User`, not a mid-project user-model swap.

`makemigrations --check --dry-run` reports no pending model changes.

---

## 5. Security decisions

- `DJANGO_SECRET_KEY` is required; the settings module raises
  `ImproperlyConfigured` if it is missing.
- `.env`, `.dev-credentials`, `db.sqlite3` and `staticfiles/` are git-ignored.
- `DEBUG` defaults to `False`; the local `.env` explicitly enables it.
- Logout accepts POST only (Django's default), with a CSRF token on every form.
- `X_FRAME_OPTIONS = DENY`, content-type sniffing disabled, same-origin referrer
  policy, `HttpOnly` session cookies and `SameSite=Lax` cookies.
- With `DEBUG=False`, secure cookies are enabled automatically; HSTS and SSL
  redirect are opt-in environment settings to avoid breaking local runs.
- The `admin` superuser created for local verification is optional. Its password
  lives only in the git-ignored `.dev-credentials` file and should be changed.

---

## 6. Test coverage

Command:

```powershell
.\.venv\Scripts\python.exe manage.py test
```

Result: **31 tests passed** in ~3.5 seconds.

| Area | Coverage |
| ---- | -------- |
| Authentication | Page render, branding, valid/invalid login, `next` redirect, authenticated redirect, CSRF enforcement |
| Session | POST logout, GET rejection (405), session clearing, confirmation message |
| Access control | Anonymous redirects for dashboard and all eight placeholders |
| Dashboard | Render, template use, greeting, user name, checklist, four stat cards |
| Navigation | Nine unique destinations, labels/icons, active state, all URLs resolve |
| Placeholders | Every module renders coming-soon content; stable URLs; unknown path 404 |
| Configuration | SQLite engine, secret-key presence, auth redirects, template/static paths |

---

## 7. Verification performed

```text
python manage.py check
→ System check identified no issues (0 silenced).

python manage.py makemigrations --check --dry-run
→ No changes detected

python manage.py migrate
→ 13 migrations applied (contenttypes, auth, admin, sessions)

python manage.py test
→ Ran 31 tests — OK

python manage.py collectstatic --noinput
→ 134 static files copied to staticfiles/ (deployment check only)

python manage.py runserver 127.0.0.1:8000
→ server started; GET /login/ 200, GET / 302 → /login/?next=/
```

Manual browser checks (Chromium, 912 px viewport):

- Sign-in page renders with title `Sign in · Academic Hub` and no console errors.
- Login redirects to the dashboard; welcome message, four stat cards, eight
  module cards and nine navigation links render.
- Sidebar drawer opens, locks page scroll, shows the scrim, closes on Escape and
  returns focus to the menu button.
- `/timetable/` renders its coming-soon page, roadmap and active nav state.
- Sign-out returns to `/login/` with a success message.
- No horizontal overflow at the tested viewport.

The `site_name` key is intentionally not used in templates: Django's `LoginView`
injects its own `site_name` value, which would overwrite project branding. The
context processor exposes `workspace_name` instead.

---

## 8. Known limitations

- Dashboard metrics are explicit placeholders, not invented data.
- Module phase ordering is not assigned; every non-dashboard page is a uniform
  "coming soon" destination.
- No custom 404/500 templates yet (Django defaults are used).
- No registration, password reset, profile editing or email configuration.
- SQLite and Django's development server are for local use only.
- `collectstatic` output is generated but not served by a production web server.
- The master context and phase prompt were unavailable, as noted in section 1.

---

## 9. Ready for Phase 2 when approved

Before starting the next phase:

1. Restore `MASTER_PROJECT_CONTEXT.md` and `prompts/PHASE_02_*.md` (if they
   exist elsewhere).
2. Confirm the module order so registry descriptions/statuses stay accurate.
3. Confirm whether a `Profile` model or custom user model is planned; this
   decision should be locked before data-heavy phases.
4. Change the local `admin` password or delete the demo account if it is not
   wanted.
