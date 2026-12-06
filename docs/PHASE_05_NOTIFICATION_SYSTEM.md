# Phase 5 — PWA Installability and Web Push Notifications

Phase 5 turns the Academic Hub into an installable Progressive Web App and adds
a server-side reminder system that can push notifications to a phone or laptop,
including while the app is not open (subject to browser and operating-system
support).

The phase builds on the Phase 1 workspace, the Phase 2 timetable and calendar,
the Phase 3 study planner and the Phase 4 journal. It does **not** change any
Phase 1–4 model. Everything new lives in one app, `notifications`.

The guiding rules are simple and deliberately conservative:

1. **Permission is not a schedule.** Granting notification permission never
   creates a reminder. A server-side scheduler must run.
2. **The server is the source of truth.** Reminders are created and delivered by
   a management command, not by the browser.
3. **Never claim more than was delivered.** When the server, the scheduler or the
   VAPID keys are missing, the app records the reminder and says honestly that it
   was not pushed.

---

## 1. Scope delivered

- A new `notifications` app owning notification history, preferences, device
  subscriptions, the push endpoints and the PWA surface.
- A standards-based Web Push transport built on `pywebpush` with VAPID
  application-server keys.
- A web app manifest, a root-scope service worker, generated PNG icons and an
  offline fallback page, so the app installs in Chrome and Edge on Windows and
  Android.
- Eight reminder categories covering lectures, study sessions, assignment
  deadlines, CAT/exam events, CR follow-ups, personal tasks, a morning briefing
  and an evening review.
- Configurable preferences: per-category switches, lead times, daily briefing and
  review times, quiet hours and timezone (default `Africa/Dar_es_Salaam`).
- Device subscription management: register, rename, deactivate, reactivate and
  remove; expired subscriptions are deactivated automatically.
- Reliability features: server-side scheduling, duplicate prevention through a
  unique `dedupe_key`, per-device delivery tracking, bounded retries, expired
  subscription handling and structured logging.
- In-app notification history with search, status/category filters and unread
  handling, plus an unread badge in the top bar.

Out of scope: email/SMS delivery, per-user data ownership, tasks/projects,
analytics, settings, and automatic creation of journal or planner records.

---

## 2. Data model

`notifications/models.py` defines four models. The migration is
`notifications/0001_initial.py`.

### `NotificationPreference`

One row per user, created lazily by `NotificationPreference.for_user()`.

| Field | Purpose |
| --- | --- |
| `user` | One-to-one link to the user. |
| `timezone` | IANA timezone used for reminder times and quiet hours. Defaults to the app timezone (`Africa/Dar_es_Salaam`). |
| `push_enabled` | Master switch. Off stops all push delivery but keeps history. |
| `lecture_reminders` | Lecture reminders on/off. |
| `study_reminders` | Study-session reminders on/off. |
| `assignment_reminders` | Assignment-deadline reminders on/off. |
| `exam_reminders` | CAT/test/exam reminders on/off. |
| `cr_followup_reminders` | CR follow-up reminders on/off. |
| `personal_task_reminders` | Personal task reminders on/off. |
| `morning_briefing` | Daily summary on/off. |
| `evening_review` | Daily review on/off. |
| `morning_briefing_time` | Local time of the morning briefing (default 06:30). |
| `evening_review_time` | Local time of the evening review (default 21:00). |
| `lecture_lead_minutes` | Minutes before a lecture (default 15). |
| `study_lead_minutes` | Minutes before a study block (default 10). |
| `assignment_lead_hours` | Hours before an assignment deadline (default 24). |
| `exam_lead_hours` | Hours before a CAT/exam (default 48). |
| `cr_followup_lead_days` | Days before a CR follow-up date (default 1). |
| `personal_task_lead_minutes` | Minutes before a personal task (default 30). |
| `quiet_hours_enabled` | Whether quiet hours apply. |
| `quiet_hours_start`, `quiet_hours_end` | Quiet-hour bounds (default 22:00 → 07:00). |
| `created_at`, `updated_at` | Audit timestamps. |

Validation rules:

- the timezone must exist in the system timezone database;
- quiet hours must end at a different time from when they start when enabled;
- minute leads are capped at 240, hour leads at 336 (two weeks), and the CR lead
  at 30 days.

`is_within_quiet_hours(moment)` handles windows that span midnight (for example
22:00 → 07:00) and windows inside a single day. `quiet_hours_end_at(moment)`
returns the next instant quiet hours end, used to defer rather than drop a
reminder.

### `DeviceSubscription`

One Web Push subscription per browser/device.

| Field | Purpose |
| --- | --- |
| `user` | Owner of the subscription. |
| `endpoint` | The push-service URL. Unique, so re-subscribing updates in place. |
| `p256dh`, `auth` | The subscription's public key and auth secret. |
| `device_label` | Friendly name such as "Pixel 8" or "Work laptop". |
| `user_agent` | Recorded on subscribe to help identify the device. |
| `is_active` | Whether the device should receive push. |
| `failure_count` | Consecutive failures, reset on success. |
| `last_success_at`, `last_failure_at`, `last_error` | Delivery diagnostics. |
| `created_at`, `updated_at` | Timestamps. |

`display_label` falls back to the endpoint host when no friendly name is set.
`deactivate(reason)` flips `is_active` off and records why.

### `Notification`

A logical reminder plus its delivery state. It is created by the scheduler
*before* delivery, so the in-app history is complete even when push fails or no
device is registered.

| Field | Purpose |
| --- | --- |
| `user` | Recipient. |
| `category` | One of the ten categories (see below). |
| `title`, `body` | The visible text. |
| `url` | In-app destination opened when the notification is clicked. |
| `dedupe_key` | Stable, **unique** identity that prevents duplicates. |
| `source_type`, `source_id` | The record that produced the reminder. |
| `scheduled_for` | When the reminder should fire (stored in UTC). |
| `status` | `pending`, `sent`, `failed`, `skipped`, `cancelled`. |
| `is_read`, `read_at` | In-app read state. |
| `sent_at`, `attempts`, `last_error` | Delivery bookkeeping. |
| `created_at`, `updated_at` | Timestamps. |

Categories: `lecture`, `study_session`, `assignment`, `exam`, `cr_followup`,
`personal_task`, `morning_briefing`, `evening_review`, `test` and `system`. The
eight non-system categories are the ones a user can switch on or off
(`TUNABLE_CATEGORIES`).

`delivery_summary` counts per-device delivery states for the detail page.

### `NotificationDelivery`

One row per `Notification` × `DeviceSubscription`, enforced by a unique
constraint. Records `status` (`pending`, `success`, `failed`, `expired`),
`attempts`, `http_status`, `error` and `sent_at`, so delivery and failure are
tracked per device.

Notifications are never deleted by delivery. A failed or skipped reminder stays
in the history with its reason, which is what makes the system auditable.

---

## 3. Reminder sources and scheduling

`scheduling.py` is pure planning: it decides *which* reminders should exist and
*when* they should fire, and returns `ReminderCandidate` objects. It never
touches the network or the database, which keeps it easy to test.

| Category | Source | Fires |
| --- | --- | --- |
| Lecture | `academics.TimetableSession` | `lecture_lead_minutes` before the session start. |
| Study session | `planner.StudySession` (status `planned`) | `study_lead_minutes` before the block start. |
| Assignment deadline | `academics.AcademicEvent` (`assignment`, `deadline`) | `assignment_lead_hours` before the event; end of day when no start time. |
| CAT/exam | `academics.AcademicEvent` (`cat`, `test`, `exam`) | `exam_lead_hours` before the event start. |
| CR follow-up | `journal.CRNote` (active status, follow-up set) | `cr_followup_lead_days` before the follow-up date. |
| Personal task | `journal.Activity` (`personal_task`, open status) | `personal_task_lead_minutes` before the task; 08:00 when no start time. |
| Morning briefing | All of the above | `morning_briefing_time` each day in the window. |
| Evening review | Journal and planner outcomes | `evening_review_time` each day in the window. |

The scheduler looks at a window of `now − NOTIFICATION_GRACE_HOURS` (default 2)
to `now + NOTIFICATION_LOOKAHEAD_HOURS` (default 26). A reminder whose fire time
falls outside the window is ignored; a reminder inside the window but in the past
is still created so it is not lost.

### Duplicate prevention

Every candidate carries a stable `dedupe_key`, for example
`lecture:<session>:<date>:<lead>`, `briefing:<user>:<date>` or
`cr:<note>:<follow-up-date>`. `Notification.dedupe_key` is unique, and collection
uses `get_or_create`, so running the scheduler repeatedly never creates the same
reminder twice. The collection summary reports both `created` and
`duplicates_prevented`.

### Quiet hours

When a candidate's fire time falls inside quiet hours, the reminder is **deferred
to the end of the quiet window** rather than dropped, and its `dedupe_key` is
unchanged so it is never created twice. A `--dry-run` pass reports what would be
created without writing anything.

---

## 4. Delivery, retries and reliability

`services.py` owns collection, delivery, retries and reporting.

- **Collection.** `collect_reminders()` creates pending `Notification` rows for
  every active user (or a single user) inside the current window.
- **Delivery.** `deliver_notification()` sends a pending notification to every
  active device, writing a `NotificationDelivery` row per device.
- **Scheduler pass.** `run_scheduler()` collects, then delivers everything due.
- **Reporting.** `unread_count()`, `mark_all_read()` and `dashboard_summary()`
  power the badge and the dashboard.

Delivery is honest about why nothing was sent:

- `push_enabled` off → `skipped` with a reason;
- VAPID keys missing → `skipped` explaining the server is not configured;
- no active device → `skipped` explaining there is no subscription.

Delivery outcomes:

- **Success** marks the delivery `success`, resets the device failure count and
  records `last_success_at`.
- **Expired** (HTTP 404 or 410 from the push service) marks the delivery
  `expired` and **deactivates** the subscription, because the endpoint no longer
  exists.
- **Failure** increments the device `failure_count` and the notification
  `attempts`. The notification returns to `pending` for a retry until it reaches
  `NOTIFICATION_MAX_ATTEMPTS` (default 3), after which it becomes `failed`.

A partial success across several devices counts the notification as `sent`, while
each device keeps its own outcome. `push.py` wraps `pywebpush` in `send_web_push`,
which never raises and converts push-service errors into `PushResult` values.
Both the `notifications` and `notifications.push` loggers are configured through
`NOTIFICATION_LOG_LEVEL`.

---

## 5. Progressive Web App

The PWA surface is served from the site root so the service worker controls the
whole origin.

- **Manifest** — `/manifest.webmanifest` returns a JSON manifest with name,
  short name, `start_url` `/`, `scope` `/`, `display` `standalone`, theme colour,
  three icons (192, 512 and a 512 maskable) and four shortcuts (Dashboard,
  Timetable, Study planner, Notifications).
- **Service worker** — `/service-worker.js` is served with
  `Service-Worker-Allowed: /` and an `application/javascript` content type, which
  browsers require before registering a worker from a nested path. It is
  rendered from a template so the cache name is versioned
  (`academic-hub-<APP_VERSION>`).
- **Caching** — the worker precaches the offline page, the stylesheet, the app
  script, the favicon and the 192 icon. Navigations are network-first with the
  offline page as fallback; static assets under the static prefix are
  cache-first.
- **Offline page** — `/offline/` is a small, dependency-free page shown when the
  network is unavailable. It renders without authentication.
- **Icons** — generated locally by `python manage.py generate_pwa_icons`, which
  draws the PNGs with the standard library only (no image dependency):
  `pwa-192.png`, `pwa-512.png`, `pwa-maskable-512.png` and
  `apple-touch-icon.png`.
- **Install prompt** — the manifest, theme colour, apple-touch icon and service
  worker together make the app installable in Chrome and Edge on Windows and on
  Android. The workspace shell is already responsive down to a single column.

The service worker is registered by `static/js/app.js` in secure contexts only
(`window.isSecureContext`), so it does not run over plain HTTP on a non-localhost
host.

---

## 6. Web Push

Push delivery is standards-based and server-driven.

- **VAPID keys.** `PUSH_VAPID_PUBLIC_KEY` and `PUSH_VAPID_PRIVATE_KEY` identify
  this server to push services. The public key is shared with browsers through
  `/notifications/vapid-key/`; the private key stays in `.env`. When either key is
  blank the app records reminders but cannot push them.
- **Subscribe flow.** On the devices page, `static/js/push.js` requests
  notification permission, registers the service worker, subscribes through the
  `PushManager` with the public VAPID key, and POSTs the subscription to
  `/notifications/subscribe/`. The endpoint is unique, so re-subscribing
  reactivates and refreshes an existing device.
- **Unsubscribe.** `subscription.unsubscribe()` in the browser is followed by a
  POST to `/notifications/unsubscribe/`, which deactivates the stored device.
- **Renewal.** The service worker listens for `pushsubscriptionchange` and
  re-registers the new subscription with the server.
- **Display.** The worker listens for `push`, shows the notification with the
  title, body, icon and tag, and opens the in-app destination on
  `notificationclick`, focusing an existing window when one is open.
- **Test push.** `/notifications/test/` queues an immediate test notification and
  attempts delivery, reporting honestly whether it was sent, skipped or failed.

The service worker's push payload carries the destination `url`, the `tag`
(the notification's `dedupe_key`, so an updated reminder replaces the previous
banner instead of stacking) and the notification `id`.

---

## 7. Routes

| Route | Name | Purpose |
| --- | --- | --- |
| `/manifest.webmanifest` | `notifications:manifest` | Web app manifest (public). |
| `/service-worker.js` | `notifications:service_worker` | Root-scope service worker (public). |
| `/offline/` | `notifications:offline` | Offline fallback page (public). |
| `/healthz/` | `notifications:healthz` | Readiness probe (public). |
| `/notifications/` | `notifications:list` | Notification history with filters. |
| `/notifications/read-all/` | `notifications:read_all` | Mark everything read (POST). |
| `/notifications/preferences/` | `notifications:preferences` | Reminder and quiet-hour settings. |
| `/notifications/devices/` | `notifications:devices` | Device subscription list. |
| `/notifications/devices/<pk>/rename/` | `notifications:device_rename` | Rename a device. |
| `/notifications/devices/<pk>/deactivate/` | `notifications:device_deactivate` | Stop pushing to a device (POST). |
| `/notifications/devices/<pk>/activate/` | `notifications:device_activate` | Reactivate a device (POST). |
| `/notifications/devices/<pk>/delete/` | `notifications:device_delete` | Remove a device (POST). |
| `/notifications/subscribe/` | `notifications:subscribe` | Register/refresh a subscription (POST, JSON). |
| `/notifications/unsubscribe/` | `notifications:unsubscribe` | Deactivate a subscription (POST, JSON). |
| `/notifications/vapid-key/` | `notifications:vapid_key` | Expose the public VAPID key. |
| `/notifications/test/` | `notifications:test_push` | Queue a test push (POST). |
| `/notifications/<pk>/` | `notifications:detail` | Reminder detail and delivery state. |
| `/notifications/<pk>/read/` | `notifications:read` | Mark one read (POST). |
| `/notifications/<pk>/unread/` | `notifications:unread` | Mark one unread (POST). |

The manifest, service worker, offline page and health probe are public by design
(the worker must be reachable before a session exists). Every other route is
`login_required`; mutating routes are POST-only and CSRF-protected, and redirects
honour only local `next` targets.

---

## 8. Deployment and operations

Real push delivery requires three things, and none of them is optional:

1. **A running server** reachable by the browser.
2. **A running scheduler.** Reminders are only created and delivered while
   `run_notification_scheduler` is running. Nothing happens if it is stopped.
3. **HTTPS (or `localhost`) and VAPID keys**, because service workers and the
   Push API are only available in secure contexts.

### Scheduler

Run one pass:

```powershell
.\.venv\Scripts\python.exe manage.py run_notification_scheduler
```

Run continuously (sleeping `--interval` seconds between passes):

```powershell
.\.venv\Scripts\python.exe manage.py run_notification_scheduler --loop --interval 300
```

Useful flags: `--user <username>` to limit collection, `--dry-run` to report
without writing or sending, and `--no-collect` / `--no-deliver` to run half a
pass.

Production options:

- **Linux/systemd or cron** — a systemd timer or a cron entry such as
  `*/5 * * * * cd /srv/academic-hub && .venv/bin/python manage.py run_notification_scheduler`.
- **Windows Task Scheduler** — create a Basic Task that runs every 5 minutes,
  with the action
  `C:\path\to\.venv\Scripts\python.exe` and the argument
  `manage.py run_notification_scheduler`, started in the project directory.
- **Process manager** — run the `--loop` mode under a supervisor (systemd,
  NSSM, supervisord) so a crashed scheduler restarts.

### VAPID keys

Generate a pair once per deployment:

```powershell
python -c "from py_vapid import Vapid; v=Vapid(); v.generate_keys(); print('public :', v.public_key); print('private:', v.private_key)"
```

Put the public key in `VAPID_PUBLIC_KEY`, the private key in `VAPID_PRIVATE_KEY`
and a contact address in `VAPID_ADMIN_EMAIL` (or `VAPID_SUBJECT`) in `.env`. Keep
the private key secret.

### Static files and icons

```powershell
.\.venv\Scripts\python.exe manage.py collectstatic --noinput
.\.venv\Scripts\python.exe manage.py generate_pwa_icons   # only if branding changes
```

Serve static files through a real web server in production, and terminate TLS so
the origin is HTTPS.

---

## 9. Integration with Phases 1–4

- **Timetable** — lectures come from `TimetableSession`; a reminder links back to
  the session's edit page.
- **Calendar** — assignment and exam reminders come from `AcademicEvent`; the
  link opens the event.
- **Planner** — study reminders come from planned `StudySession` rows and link to
  the block detail page.
- **Journal** — CR follow-up reminders come from active `CRNote` rows, and
  personal-task reminders from open `Activity` rows of type `personal_task`. The
  morning briefing and evening review summarise the same records.
- **Workspace shell** — `base.html` adds the manifest link, theme colour,
  apple-touch icon, a top-bar bell with an unread badge and a `{% block scripts %}`
  hook. Navigation gains a live "Notifications" item.

None of this modifies Phase 1–4 models; the notifications app only reads them.

---

## 10. Design

Phase 5 reuses the established design tokens and components. New CSS is appended
to `static/css/app.css` under a marked Phase 5 section, and new icons (`bell`,
`bell-off`, `device`, `send`, `clock-off`) were added to the SVG sprite. The
preferences, devices and history pages use the shared form and list components,
and the layout stays responsive down to a single column. `static/js/push.js`
drives the subscribe/unsubscribe flow; everything else degrades gracefully
without JavaScript.

---

## 11. Testing

`notifications/tests/` contains **83 tests**:

- **Models (24)** — preference defaults and idempotent creation, quiet-hour maths
  (including windows spanning midnight), timezone validation and fallback,
  device labels and subscription shape, deactivation, notification flags, read/
  unread round-trips, the unique `dedupe_key`, per-device delivery summaries and
  the one-delivery-per-device constraint.
- **Scheduling (16)** — window bounds, one test per reminder category, lead-time
  behaviour, assignment end-of-day defaulting, dedupe keys, disabled categories,
  quiet-hour deferral keeping the same dedupe key, and window exclusion.
- **Delivery (16)** — every skip path (push off, missing VAPID keys, no device),
  successful delivery bookkeeping, payload contents, retry-then-give-up, expired
  subscription deactivation, partial success, `deliver_due` filtering, read
  reporting, duplicate prevention on repeated collection, dry runs, the scheduler
  pass and the management command (dry run, real pass, unknown user).
- **Views (27)** — history listing, filters, search, detail read-on-open and
  owner scoping, read/unread/all-read endpoints, preferences save and validation,
  device listing/rename/activate/deactivate/delete and owner scoping, subscribe
  create/idempotent-reactivate/reject-incomplete, unsubscribe, the VAPID key
  endpoint, test push with and without a device, the dashboard unread badge, and
  the public manifest, service worker and offline routes.

The complete suite is **344 tests**, all passing on Django 6.1.3 and Python
3.15.2, with one weekend-only academic test skipped when today is not a weekend.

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
- `migrate`: `notifications/0001_initial` applied.
- `test`: 344 tests, OK.
- `collectstatic`: 8 files copied on the first run; a later run reports 0 copied
  and 131 unmodified.

An authenticated smoke test against the development database confirmed:

- dashboard, notifications, preferences and devices pages return `200`;
- `/manifest.webmanifest` returns `application/json` with three icons and
  `start_url` `/`;
- `/service-worker.js` returns `application/javascript` with
  `Service-Worker-Allowed: /` and the `academic-hub-0.5.0` cache tag;
- `/offline/` and `/healthz/` return `200`, including anonymously;
- an incomplete subscribe payload is rejected with `400`;
- an anonymous request to `/notifications/` redirects to the sign-in page.

**Real push delivery to a phone or laptop was not verified in this environment.**
It needs a running server reachable over HTTPS (or `localhost`), a browser that
has granted permission and created a subscription, and VAPID keys configured. The
delivery, retry, dedupe and expired-subscription logic is covered by tests with
the network call patched.

---

## 13. Known limitations and boundaries

- **The scheduler must run.** Permission and a subscription are necessary but not
  sufficient. No reminders are created or delivered while
  `run_notification_scheduler` is stopped.
- **Secure context required.** Service workers and Web Push need HTTPS or
  `localhost`. Plain HTTP on a LAN address will not work.
- **Browser and OS support.** Push delivery depends on the browser and operating
  system. Chrome and Edge on Windows and Chrome on Android are the intended
  targets; unsupported browsers show an explicit "Not supported" state.
- **Workspace-wide data.** Courses, sessions, events, study blocks and journal
  records are shared by the local account. Preferences and device subscriptions
  are per user.
- **No email or SMS.** Delivery is Web Push and in-app history only.
- **No rich content.** Notification titles and bodies are plain text, and the
  in-app destination is a single URL.
- **No per-module analytics.** Counts and recent items appear on the dashboard
  and the history page, but there is no notification reporting view.
- **Timezone is a setting, not an automatic detection.** The default is
  `Africa/Dar_es_Salaam` and it is configurable per deployment and per user.

These boundaries are intentional for Phase 5 and can be extended later without
changing the Phase 1–4 foundations.
