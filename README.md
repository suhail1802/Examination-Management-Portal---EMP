# Examination Management Portal (EMP) – V2

A role-based web application where **Admin**, **Examiners** and **Students** manage examination
scheduling, slot creation and booking, rubric-based evaluation and result publication.

| Layer | Technology (only what the brief allows) |
|---|---|
| API | **Flask** (JSON API, token auth) |
| UI | **Vue 3** (loaded from `static/vendor`, no build step) + **Bootstrap 5** (only CSS framework) + Chart.js for charts |
| Entry point | One **Jinja2** template (`templates/index.html`) – used only to serve the Vue app |
| Database | **SQLite**, created programmatically on first start (`db.py`) |
| Cache | **Redis** (with expiry; auto-fallback to in-process memory if Redis is down) |
| Batch jobs | **Celery** + **Redis** (broker/result backend), Celery Beat for schedules |

Everything runs on a laptop. All JS/CSS libraries are vendored in `static/vendor/`, so the UI works **offline**.

---

## 1. Quick start

```bash
# 1. (optional) virtual env
python -m venv venv && source venv/bin/activate        # Windows: venv\Scripts\activate

# 2. dependencies (Flask, redis client, celery)
pip install -r requirements.txt

# 3. start Redis  (needed for caching + Celery; the app still runs without it)
redis-server                                           # Windows: use WSL / Memurai / Docker: docker run -p 6379:6379 redis

# 4. (optional) load demo data
python seed_demo.py --reset

# 5. run the web app
python app.py                                          # http://127.0.0.1:5000
```

The first start creates `instance/emp.sqlite3`, all tables, and the **single Admin** account – no manual DB work.

### Background workers (separate terminals, from the project folder)

```bash
celery -A jobs.celery_app.celery worker --loglevel=info          # add  --pool=solo  on Windows
celery -A jobs.celery_app.celery beat   --loglevel=info          # the two scheduled jobs
```

If no worker is running, user-triggered jobs (CSV export, "run now" buttons) run **inline** so a demo never hangs;
the UI tells you which mode was used. Scheduled jobs always need Beat + a worker.

### Logins

| Role | Email | Password |
|---|---|---|
| Admin (pre-created) | `admin@emp.local` | `Admin@123` |
| Examiners (after `seed_demo.py`) | `asha.rao@emp.local`, `vikram.mehta@emp.local`, `neha.iyer@emp.local` | `Examiner@123` |
| Students (after `seed_demo.py`) | `student1@emp.local` … `student8@emp.local` | `Student@123` |

Students can also register themselves at `/#/register`. Examiners can only be created by the Admin.
Change the Admin credentials with `EMP_ADMIN_EMAIL` / `EMP_ADMIN_PASSWORD` **before the first run**.

---

## 2. Requirement checklist

| Requirement from the brief | Where |
|---|---|
| Flask API / Vue UI / Bootstrap only / SQLite / Redis / Celery | whole project |
| DB created programmatically, one admin created in code | `db.py` (`init_db`, unique index guarantees a single admin) |
| Unified user model + RBAC + token auth | `users.role`, `auth.py` (signed tokens, `login_required(role)`) |
| Student register/login; Admin & Examiner login only | `routes/auth_routes.py` |
| Admin: courses, exams, rubrics, examiners, timelines, open/close slot creation & booking, view all slots/bookings, reschedule, change examiner, search, publish results, reports | `routes/admin_routes.py`, `routes/admin_ops_routes.py`, `static/js/views/admin_*.js` |
| Examiner: assigned exams, create/update/remove slots in the creation window, view booked students, rubric evaluation, marks + remarks, mark completed | `routes/examiner_routes.py` |
| Student: dashboard, search/filter exams, book one slot per exam, cancel before deadline, history, results + feedback, edit profile | `routes/student_routes.py`, `routes/common_routes.py` |
| Slots only in creation period / booking only in booking period | `services.in_window`, `examiner_routes._slot_creation_guard`, `student_routes.book_slot` |
| One slot per exam, no overbooking, auto "Full" | DB partial unique index + `BEGIN IMMEDIATE` transaction + `sync_slot_seats` |
| Examiner evaluates only own students | `examiner_routes._my_booking` |
| Complete history kept | `history_log` table, soft-deactivation instead of delete, Admin "History" page |
| **Celery (a)** daily reminder | `jobs/tasks.py: daily_exam_reminder` – Google Chat webhook + email, beat at 08:00 |
| **Celery (b)** monthly HTML report to Admin | `jobs/tasks.py: monthly_exam_report` – beat on day 1 |
| **Celery (c)** CSV export, alert when done | `jobs/tasks.py: export_exam_history` – in-app alert + email |
| Redis caching + expiry | `cache.py`; exams, schedules (slots) and rubrics, TTLs in `config.py`, `X-Cache` header shows HIT/MISS |
| Optional: ChartJS analytics, responsive UI, add-to-desktop (PWA), HTML5 + backend validation, notifications, result emails, downloadable scorecard | implemented |

---

## 3. Using the demo (suggested viva walkthrough)

1. **Admin** → *Examinations* → open **SQL Practical** (Booking Open) → look at Overview, Rubric, Slots, Bookings.
2. **Admin** → *Examinations* → **Project Demo – Sprint Review** is in *Slot Creation*; **ML Assessment** is a *Draft*:
   assign examiners, set the timeline, add rubric criteria, press **Open slot creation**.
3. **Examiner** (`neha.iyer@emp.local`) → *My examinations* → create a slot (note it is rejected when outside the window or overlapping).
4. Admin → **Open student booking** (blocked until slots + rubric exist).
5. **Student** → book a slot; try booking twice or a full slot (refused); cancel.
6. **Examiner** → *Booked students* → **Evaluate** (rubric marks → weighted total computed on the server) → Submit.
7. Admin → *Results* tab → **Publish**. Student sees marks, feedback, downloads the scorecard.
8. Student → dashboard → **Export history (CSV)** → alert → download.
9. Admin → *Reports* → preview the monthly report, **Run daily reminder now**.

Outgoing email with no SMTP configured is written as `.eml` files to `instance/outbox/` (open them to see the message).

---

## 4. Configuration (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `EMP_REDIS_URL` | `redis://localhost:6379/0` | cache |
| `EMP_CELERY_BROKER_URL` / `EMP_CELERY_RESULT_BACKEND` | redis db 1 / 2 | Celery |
| `EMP_DAILY_REMINDER_HOUR` / `_MINUTE` | 8 / 0 | time of the daily reminder |
| `EMP_REMINDER_LOOKAHEAD_DAYS` | 1 | remind for today + N days |
| `EMP_GCHAT_WEBHOOK_URL` | empty | Google Chat incoming webhook for reminders |
| `EMP_SMTP_HOST/PORT/USER/PASSWORD/USE_TLS`, `EMP_MAIL_FROM` | empty | real email; empty = write to outbox |
| `EMP_TIMEZONE` | `Asia/Kolkata` | Celery schedule + "today" for windows |
| `EMP_SECRET_KEY` | dev key | **set this in any real deployment** |
| `EMP_ADMIN_EMAIL` / `EMP_ADMIN_PASSWORD` | `admin@emp.local` / `Admin@123` | first-run admin |
| `EMP_TASK_INLINE_FALLBACK` | 1 | run user-triggered jobs inline if no worker |

---

## 5. Tests

```bash
redis-server --port 6390 --save "" &        # tests use a throwaway Redis db (set EMP_TEST_REDIS to change)
python -m pytest tests -q                   # 17 end-to-end API tests
```

They cover the full life cycle, role isolation, window rules, concurrent booking (8 students racing for 1 seat – exactly one wins),
cache hits/invalidation, all Celery task bodies, and the beat schedule.

---

## 6. Project layout

```
app.py              Flask app factory + entry point          config.py   settings (env overridable)
db.py               SQLite schema + admin creation           auth.py     tokens + role decorator
cache.py            Redis cache helpers                      services.py shared business rules/statistics
utils.py            validation, pagination, errors           reports_html.py  HTML for report/reminder/scorecard
routes/             auth, common, admin, admin_ops, examiner, student blueprints
jobs/               celery_app (schedule), tasks, messaging, dispatcher
templates/index.html  single Jinja2 entry point
static/js/          core.js (api/store), components.js, app.js (router/shell), views/*.js (Vue screens)
static/vendor/      Vue, Bootstrap, Chart.js (offline)      static/sw.js + manifest  → installable PWA
seed_demo.py        demo data via the real API               tests/       pytest suite
docs/               PROJECT_REPORT.md, er_diagram.png/.mmd
```

## 7. Design decisions worth knowing

* **Seat safety:** booking runs inside `BEGIN IMMEDIATE`; seats are *recomputed* from the bookings table (never ±1 counters), and a partial unique index blocks duplicate bookings even if app code is bypassed.
* **Marks:** the examiner enters per-criterion marks; the server computes the weighted total, so a typed-in total can never disagree with the rubric.
* **History is never erased:** courses/examiners with history are deactivated instead of deleted; cancelled slots and bookings stay in the database.
* **Cache correctness:** every write invalidates the affected keys, so a student never sees a stale seat count.
* **Tokens:** signed (itsdangerous), expire after 12 h, and stop working after a password change.
