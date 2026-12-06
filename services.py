import calendar
from datetime import date, timedelta

from utils import ApiError, now_local, today_str

EXAM_SELECT = """
SELECT e.*, c.code AS course_code, c.name AS course_name, c.status AS course_status,
       (SELECT COUNT(*) FROM slots s WHERE s.exam_id = e.id AND s.status != 'Cancelled') AS slot_count,
       (SELECT COUNT(*) FROM bookings b WHERE b.exam_id = e.id AND b.status != 'Cancelled') AS booking_count,
       (SELECT COUNT(*) FROM exam_examiners x WHERE x.exam_id = e.id) AS examiner_count
FROM exams e JOIN courses c ON c.id = e.course_id
"""

SLOT_SELECT = """
SELECT s.*, u.name AS examiner_name, e.name AS exam_name, e.status AS exam_status,
       e.duration_minutes AS duration_minutes, c.code AS course_code,
       (s.capacity - s.available_seats) AS booked_count
FROM slots s
JOIN users u ON u.id = s.examiner_id
JOIN exams e ON e.id = s.exam_id
JOIN courses c ON c.id = e.course_id
"""


# ------------------------------------------------------------- exam phases ----
def in_window(start, end, today=None):
    today = today or today_str()
    return bool(start and end and start <= today <= end)


def add_flags(exam):
    """Add computed flags describing what is allowed right now."""
    exam["slot_creation_active"] = (exam["status"] == "Slot Creation"
                                    and in_window(exam["slot_create_start"], exam["slot_create_end"]))
    exam["booking_active"] = (exam["status"] == "Booking Open"
                              and in_window(exam["booking_start"], exam["booking_end"]))
    exam["results_published"] = bool(exam["results_published"])
    return exam


def get_exam(conn, exam_id, required=True):
    row = conn.execute(EXAM_SELECT + " WHERE e.id = ?", (exam_id,)).fetchone()
    if row is None:
        if required:
            raise ApiError("Examination not found.", 404)
        return None
    return add_flags(dict(row))


def exam_examiners(conn, exam_id):
    rows = conn.execute(
        "SELECT u.id, u.name, u.email, p.department, x.status AS assignment_status "
        "FROM exam_examiners x JOIN users u ON u.id = x.examiner_id "
        "LEFT JOIN examiner_profiles p ON p.user_id = u.id "
        "WHERE x.exam_id = ? ORDER BY u.name", (exam_id,)).fetchall()
    return [dict(r) for r in rows]


def exam_rubrics(conn, exam_id):
    rows = conn.execute(
        "SELECT id, exam_id, criterion_name, max_marks, weightage, description, position "
        "FROM rubrics WHERE exam_id = ? ORDER BY position, id", (exam_id,)).fetchall()
    return [dict(r) for r in rows]


def is_assigned(conn, exam_id, examiner_id):
    return conn.execute("SELECT 1 FROM exam_examiners WHERE exam_id = ? AND examiner_id = ?",
                        (exam_id, examiner_id)).fetchone() is not None


# ------------------------------------------------------------------- slots ----
def sync_slot_seats(conn, slot_id):
    """Recompute available seats + Full/Available status from the bookings table.
    Deriving it (instead of +1/-1 counters) means the number can never drift."""
    slot = conn.execute("SELECT id, capacity, status FROM slots WHERE id = ?", (slot_id,)).fetchone()
    if slot is None:
        return
    used = conn.execute(
        "SELECT COUNT(*) FROM bookings WHERE slot_id = ? AND status IN ('Booked','Completed')",
        (slot_id,)).fetchone()[0]
    available = max(0, slot["capacity"] - used)
    status = slot["status"]
    if status in ("Available", "Full"):
        status = "Full" if available == 0 else "Available"
    conn.execute("UPDATE slots SET available_seats = ?, status = ? WHERE id = ?",
                 (available, status, slot_id))


def examiner_overlap(conn, examiner_id, slot_date, start, end, exclude_slot_id=None):
    row = conn.execute(
        "SELECT id FROM slots WHERE examiner_id = ? AND slot_date = ? AND status != 'Cancelled' "
        "AND start_time < ? AND end_time > ? AND id != ? LIMIT 1",
        (examiner_id, slot_date, end, start, exclude_slot_id or -1)).fetchone()
    return row is not None


def student_clash(conn, student_id, slot_date, start, end, exclude_booking_id=None):
    row = conn.execute(
        "SELECT b.id FROM bookings b JOIN slots s ON s.id = b.slot_id "
        "WHERE b.student_id = ? AND b.status = 'Booked' AND s.slot_date = ? "
        "AND s.start_time < ? AND s.end_time > ? AND b.id != ? LIMIT 1",
        (student_id, slot_date, end, start, exclude_booking_id or -1)).fetchone()
    return row is not None


def minutes_between(start, end):
    sh, sm = map(int, start.split(":"))
    eh, em = map(int, end.split(":"))
    return (eh * 60 + em) - (sh * 60 + sm)


def validate_slot_times(exam, slot_date, start, end, v=None):
    """Shared slot checks. Returns a list of (field, message) problems."""
    problems = []
    if start and end:
        length = minutes_between(start, end)
        if length <= 0:
            problems.append(("end_time", "End time must be after start time."))
        elif length < exam["duration_minutes"]:
            problems.append(("end_time", f"The slot must be at least {exam['duration_minutes']} minutes "
                                         f"(the examination duration)."))
    if slot_date and slot_date < today_str():
        problems.append(("slot_date", "Slot date cannot be in the past."))
    return problems


# ------------------------------------------------------------- evaluation ----
def compute_total(rubrics, scores, max_marks):
    """Total = weighted share of each criterion, scaled to the exam's maximum marks.
    `scores` maps rubric_id -> marks. Missing criteria count as zero (drafts)."""
    if not rubrics:
        return 0.0
    total_weight = sum(r["weightage"] for r in rubrics)
    if total_weight > 0:
        frac = sum((min(scores.get(r["id"], 0.0), r["max_marks"]) / r["max_marks"]) * r["weightage"]
                   for r in rubrics) / total_weight
        return round(frac * max_marks, 2)
    return round(min(sum(scores.get(r["id"], 0.0) for r in rubrics), max_marks), 2)


def pending_evaluations(conn, exam_id=None, examiner_id=None):
    sql = ("SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id = b.slot_id "
           "LEFT JOIN evaluations ev ON ev.booking_id = b.id "
           "WHERE b.status = 'Booked' AND (ev.id IS NULL OR ev.status != 'Submitted')")
    params = []
    if exam_id:
        sql += " AND b.exam_id = ?"
        params.append(exam_id)
    if examiner_id:
        sql += " AND s.examiner_id = ?"
        params.append(examiner_id)
    return conn.execute(sql, params).fetchone()[0]


def maybe_auto_complete_exam(conn, exam_id):
    """An exam completes once every examiner who actually has slots has finished."""
    exam = conn.execute("SELECT status FROM exams WHERE id = ?", (exam_id,)).fetchone()
    if exam is None or exam["status"] != "Closed":
        return False
    waiting = conn.execute(
        "SELECT COUNT(*) FROM exam_examiners x WHERE x.exam_id = ? AND x.status != 'Completed' "
        "AND EXISTS (SELECT 1 FROM slots s WHERE s.exam_id = x.exam_id AND s.examiner_id = x.examiner_id "
        "            AND s.status != 'Cancelled')", (exam_id,)).fetchone()[0]
    if waiting == 0:
        conn.execute("UPDATE exams SET status = 'Completed' WHERE id = ?", (exam_id,))
        return True
    return False


# -------------------------------------------------------------- statistics ----
def dashboard_counts(conn):
    one = lambda sql, *p: conn.execute(sql, p).fetchone()[0]
    return {
        "courses": one("SELECT COUNT(*) FROM courses"),
        "active_courses": one("SELECT COUNT(*) FROM courses WHERE status = 'Active'"),
        "exams": one("SELECT COUNT(*) FROM exams"),
        "students": one("SELECT COUNT(*) FROM users WHERE role = 'student'"),
        "examiners": one("SELECT COUNT(*) FROM users WHERE role = 'examiner'"),
        "slots": one("SELECT COUNT(*) FROM slots WHERE status != 'Cancelled'"),
        "bookings": one("SELECT COUNT(*) FROM bookings WHERE status != 'Cancelled'"),
        "pending_evaluations": pending_evaluations(conn),
        "published_exams": one("SELECT COUNT(*) FROM exams WHERE results_published = 1"),
    }


def chart_data(conn):
    
    popular = conn.execute(
        "SELECT e.name || ' (' || c.code || ' - ' || c.name || ')' AS label, "
        "COUNT(b.id) AS value FROM exams e "
        "JOIN courses c ON c.id = e.course_id "
        "LEFT JOIN bookings b ON b.exam_id = e.id AND b.status != 'Cancelled' "
        "GROUP BY e.id ORDER BY value DESC, e.name LIMIT 6"
    ).fetchall()

    workload = conn.execute(
        "SELECT u.name AS label, COUNT(DISTINCT s.id) AS slots, "
        "COUNT(b.id) AS bookings FROM users u "
        "LEFT JOIN slots s ON s.examiner_id = u.id AND s.status != 'Cancelled' "
        "LEFT JOIN bookings b ON b.slot_id = s.id AND b.status != 'Cancelled' "
        "WHERE u.role = 'examiner' GROUP BY u.id ORDER BY bookings DESC, u.name LIMIT 8").fetchall()
    start = (date.today() - timedelta(days=13)).isoformat()
    trend_rows = {r["day"]: r["n"] for r in conn.execute(
        "SELECT substr(booking_date, 1, 10) AS day, COUNT(*) AS n FROM bookings "
        "WHERE substr(booking_date, 1, 10) >= ? GROUP BY day", (start,)).fetchall()}
    trend = []
    for i in range(14):
        d = (date.today() - timedelta(days=13 - i)).isoformat()
        trend.append({"label": d[5:], "value": trend_rows.get(d, 0)})
    status = conn.execute("SELECT status AS label, COUNT(*) AS value FROM exams GROUP BY status").fetchall()
    return {
        "popular_exams": [dict(r) for r in popular],
        "examiner_workload": [dict(r) for r in workload],
        "booking_trend": trend,
        "exam_status": [dict(r) for r in status],
    }


def month_bounds(year, month):
    last = calendar.monthrange(year, month)[1]
    return f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}-{last:02d}"


def monthly_stats(conn, year, month):
    """Statistics for examinations whose slot date falls inside the month."""
    start, end = month_bounds(year, month)
    exams_conducted = conn.execute(
        "SELECT COUNT(DISTINCT s.exam_id) FROM slots s JOIN bookings b ON b.slot_id = s.id "
        "WHERE s.slot_date BETWEEN ? AND ? AND b.status IN ('Booked','Completed') AND s.status != 'Cancelled'",
        (start, end)).fetchone()[0]
    students_evaluated = conn.execute(
        "SELECT COUNT(DISTINCT ev.student_id) FROM evaluations ev "
        "JOIN bookings b ON b.id = ev.booking_id JOIN slots s ON s.id = b.slot_id "
        "WHERE ev.status = 'Submitted' AND s.slot_date BETWEEN ? AND ?", (start, end)).fetchone()[0]
    completed_bookings = conn.execute(
        "SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id = b.slot_id "
        "WHERE b.status = 'Completed' AND s.slot_date BETWEEN ? AND ?", (start, end)).fetchone()[0]
    pending = conn.execute(
        "SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id = b.slot_id "
        "LEFT JOIN evaluations ev ON ev.booking_id = b.id "
        "WHERE b.status = 'Booked' AND (ev.id IS NULL OR ev.status != 'Submitted') "
        "AND s.slot_date BETWEEN ? AND ?", (start, end)).fetchone()[0]
    total_bookings = conn.execute(
        "SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id = b.slot_id "
        "WHERE b.status != 'Cancelled' AND s.slot_date BETWEEN ? AND ?", (start, end)).fetchone()[0]
    cancelled = conn.execute(
        "SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id = b.slot_id "
        "WHERE b.status = 'Cancelled' AND s.slot_date BETWEEN ? AND ?", (start, end)).fetchone()[0]
    active = conn.execute(
        "SELECT u.name, u.email, COUNT(DISTINCT s.id) AS slots, "
        "SUM(CASE WHEN ev.status = 'Submitted' THEN 1 ELSE 0 END) AS evaluations "
        "FROM users u JOIN slots s ON s.examiner_id = u.id AND s.slot_date BETWEEN ? AND ? "
        "AND s.status != 'Cancelled' "
        "LEFT JOIN bookings b ON b.slot_id = s.id AND b.status IN ('Booked','Completed') "
        "LEFT JOIN evaluations ev ON ev.booking_id = b.id "
        "WHERE u.role = 'examiner' GROUP BY u.id "
        "ORDER BY evaluations DESC, slots DESC, u.name LIMIT 5", (start, end)).fetchall()
    return {
        "year": year, "month": month, "period_start": start, "period_end": end,
        "month_label": date(year, month, 1).strftime("%B %Y"),
        "exams_conducted": exams_conducted,
        "students_evaluated": students_evaluated,
        "completed_bookings": completed_bookings,
        "pending_evaluations": pending,
        "total_bookings": total_bookings,
        "cancelled_bookings": cancelled,
        "most_active_examiners": [dict(r) for r in active],
    }


def previous_month(today=None):
    today = today or now_local().date()
    first = today.replace(day=1)
    last_prev = first - timedelta(days=1)
    return last_prev.year, last_prev.month
