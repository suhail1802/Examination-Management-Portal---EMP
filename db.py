
import os
import sqlite3
from contextlib import contextmanager

from flask import g
from werkzeug.security import generate_password_hash

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin','examiner','student')),
    phone         TEXT,
    status        TEXT NOT NULL DEFAULT 'Active' CHECK (status IN ('Active','Inactive')),
    created_at    TEXT NOT NULL,
    last_login    TEXT
);

-- Database-level guarantee that only one Admin can ever exist.
CREATE UNIQUE INDEX IF NOT EXISTS ux_single_admin ON users(role) WHERE role = 'admin';

CREATE TABLE IF NOT EXISTS student_profiles (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    roll_number   TEXT,
    program       TEXT,
    year_of_study INTEGER
);

CREATE TABLE IF NOT EXISTS examiner_profiles (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    department      TEXT,
    contact_details TEXT,
    designation     TEXT
);

CREATE TABLE IF NOT EXISTS courses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name        TEXT NOT NULL,
    description TEXT,
    credits     INTEGER,
    status      TEXT NOT NULL DEFAULT 'Active' CHECK (status IN ('Active','Inactive')),
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS exams (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id         INTEGER NOT NULL REFERENCES courses(id),
    name              TEXT NOT NULL,
    exam_type         TEXT NOT NULL CHECK (exam_type IN ('Viva','Practical','Project Demo','Assessment')),
    duration_minutes  INTEGER NOT NULL CHECK (duration_minutes > 0),
    max_marks         REAL NOT NULL CHECK (max_marks > 0),
    slot_create_start TEXT NOT NULL,
    slot_create_end   TEXT NOT NULL,
    booking_start     TEXT NOT NULL,
    booking_end       TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'Draft'
                      CHECK (status IN ('Draft','Slot Creation','Booking Open','Closed','Completed')),
    instructions      TEXT,
    results_published INTEGER NOT NULL DEFAULT 0,
    published_at      TEXT,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_exams_course ON exams(course_id);
CREATE INDEX IF NOT EXISTS ix_exams_status ON exams(status);

CREATE TABLE IF NOT EXISTS exam_examiners (
    exam_id     INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    examiner_id INTEGER NOT NULL REFERENCES users(id),
    status      TEXT NOT NULL DEFAULT 'Assigned' CHECK (status IN ('Assigned','Completed')),
    PRIMARY KEY (exam_id, examiner_id)
);

CREATE TABLE IF NOT EXISTS rubrics (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id        INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    criterion_name TEXT NOT NULL,
    max_marks      REAL NOT NULL CHECK (max_marks > 0),
    weightage      REAL NOT NULL CHECK (weightage >= 0),
    description    TEXT,
    position       INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_rubrics_exam ON rubrics(exam_id);

CREATE TABLE IF NOT EXISTS slots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id         INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    examiner_id     INTEGER NOT NULL REFERENCES users(id),
    slot_date       TEXT NOT NULL,
    start_time      TEXT NOT NULL,
    end_time        TEXT NOT NULL,
    capacity        INTEGER NOT NULL CHECK (capacity > 0),
    available_seats INTEGER NOT NULL CHECK (available_seats >= 0),
    status          TEXT NOT NULL DEFAULT 'Available'
                    CHECK (status IN ('Available','Full','Cancelled','Completed')),
    meeting_link    TEXT,
    venue           TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    CHECK (available_seats <= capacity)
);
CREATE INDEX IF NOT EXISTS ix_slots_exam ON slots(exam_id);
CREATE INDEX IF NOT EXISTS ix_slots_examiner_date ON slots(examiner_id, slot_date);

CREATE TABLE IF NOT EXISTS bookings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id   INTEGER NOT NULL REFERENCES users(id),
    slot_id      INTEGER NOT NULL REFERENCES slots(id),
    exam_id      INTEGER NOT NULL REFERENCES exams(id),
    booking_date TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'Booked' CHECK (status IN ('Booked','Cancelled','Completed')),
    cancelled_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_bookings_student ON bookings(student_id);
CREATE INDEX IF NOT EXISTS ix_bookings_slot ON bookings(slot_id);
CREATE INDEX IF NOT EXISTS ix_bookings_exam ON bookings(exam_id);
-- Database-level guard: one live booking per student per examination.
CREATE UNIQUE INDEX IF NOT EXISTS ux_bookings_one_per_exam
    ON bookings(student_id, exam_id) WHERE status IN ('Booked','Completed');

CREATE TABLE IF NOT EXISTS evaluations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id      INTEGER NOT NULL UNIQUE REFERENCES bookings(id),
    student_id      INTEGER NOT NULL REFERENCES users(id),
    examiner_id     INTEGER NOT NULL REFERENCES users(id),
    total_marks     REAL,
    remarks         TEXT,
    evaluation_date TEXT,
    status          TEXT NOT NULL DEFAULT 'Draft' CHECK (status IN ('Draft','Submitted')),
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_evaluations_examiner ON evaluations(examiner_id);

CREATE TABLE IF NOT EXISTS evaluation_scores (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    evaluation_id INTEGER NOT NULL REFERENCES evaluations(id) ON DELETE CASCADE,
    rubric_id     INTEGER NOT NULL REFERENCES rubrics(id),
    marks         REAL NOT NULL,
    comment       TEXT,
    UNIQUE (evaluation_id, rubric_id)
);

CREATE TABLE IF NOT EXISTS notifications (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title      TEXT NOT NULL,
    message    TEXT NOT NULL,
    kind       TEXT NOT NULL DEFAULT 'info',
    link       TEXT,
    is_read    INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_notifications_user ON notifications(user_id, is_read);

CREATE TABLE IF NOT EXISTS export_jobs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    task_id      TEXT,
    status       TEXT NOT NULL DEFAULT 'Queued' CHECK (status IN ('Queued','Running','Completed','Failed')),
    file_name    TEXT,
    file_path    TEXT,
    error        TEXT,
    created_at   TEXT NOT NULL,
    completed_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_export_jobs_user ON export_jobs(user_id);

CREATE TABLE IF NOT EXISTS history_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    entity     TEXT NOT NULL,
    entity_id  INTEGER,
    action     TEXT NOT NULL,
    actor_id   INTEGER,
    detail     TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_history_entity ON history_log(entity, entity_id);

-- Remembers which reminders were already sent so re-running the job never double-sends.
CREATE TABLE IF NOT EXISTS reminder_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id    INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    reminder_date TEXT NOT NULL,
    channel       TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    UNIQUE (booking_id, reminder_date)
);
"""


def connect(path):
    """Open a new connection. Autocommit mode; transactions are explicit."""
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


@contextmanager
def transaction(conn):
    """BEGIN IMMEDIATE takes the write lock up front, which is what makes
    check-then-insert sequences (like booking a seat) safe under concurrency."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def get_db():
    """Per-request connection stored on flask.g."""
    from flask import current_app
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(config):
    """Create all tables and make sure the one Admin exists."""
    from utils import utc_now  # local import avoids a cycle at module load
    conn = connect(config["DATABASE_PATH"])
    try:
        conn.executescript(SCHEMA)
        row = conn.execute("SELECT id FROM users WHERE role = 'admin' LIMIT 1").fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO users (name, email, password_hash, role, status, created_at) "
                "VALUES (?, ?, ?, 'admin', 'Active', ?)",
                (config["ADMIN_NAME"], config["ADMIN_EMAIL"].lower(),
                 generate_password_hash(config["ADMIN_PASSWORD"]), utc_now()),
            )
    finally:
        conn.close()
    for folder in (config["EXPORT_DIR"], config["REPORT_DIR"], config["OUTBOX_DIR"]):
        os.makedirs(folder, exist_ok=True)
