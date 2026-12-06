import re
from datetime import date, datetime, time as dtime, timezone

from flask import jsonify, request

from config import Config

try:  # zoneinfo needs tz data; fall back to the machine's clock if it is missing
    from zoneinfo import ZoneInfo
    _TZ = ZoneInfo(Config.TIMEZONE)
except Exception:  # pragma: no cover
    _TZ = None



def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def now_local():
    return datetime.now(_TZ).replace(tzinfo=None) if _TZ else datetime.now()


def today_local():
    return now_local().date()


def today_str():
    return today_local().isoformat()


# --------------------------------------------------------------- errors ----
class ApiError(Exception):
    def __init__(self, message, status=400, fields=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.fields = fields or {}


def error_response(err):
    body = {"error": err.message}
    if err.fields:
        body["fields"] = err.fields
    return jsonify(body), err.status


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Request body must be a JSON object.", 400)
    return data



EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^\d{2}:\d{2}$")


class Validator:
    

    def __init__(self, data):
        self.data = data or {}
        self.errors = {}
        self.values = {}

    def _fail(self, key, message):
        self.errors.setdefault(key, message)
        return None

    def _raw(self, key):
        value = self.data.get(key)
        if isinstance(value, str):
            value = value.strip()
        return value

    def text(self, key, label=None, required=True, min_len=0, max_len=255, choices=None, default=None):
        label = label or key.replace("_", " ").capitalize()
        value = self._raw(key)
        if value in (None, ""):
            if required:
                return self._fail(key, f"{label} is required.")
            self.values[key] = default
            return default
        if not isinstance(value, str):
            value = str(value)
        if len(value) < min_len:
            return self._fail(key, f"{label} must be at least {min_len} characters.")
        if len(value) > max_len:
            return self._fail(key, f"{label} must be at most {max_len} characters.")
        if choices and value not in choices:
            return self._fail(key, f"{label} must be one of: {', '.join(choices)}.")
        self.values[key] = value
        return value

    def email(self, key="email", required=True):
        value = self.text(key, "Email", required=required, max_len=120)
        if value and not EMAIL_RE.match(value):
            self.values.pop(key, None)
            return self._fail(key, "Enter a valid email address.")
        if value:
            self.values[key] = value.lower()
        return self.values.get(key)

    def integer(self, key, label=None, required=True, minimum=None, maximum=None, default=None):
        label = label or key.replace("_", " ").capitalize()
        value = self._raw(key)
        if value in (None, ""):
            if required:
                return self._fail(key, f"{label} is required.")
            self.values[key] = default
            return default
        try:
            if isinstance(value, bool):
                raise ValueError
            number = int(value)
            if isinstance(value, float) and value != number:
                raise ValueError
        except (TypeError, ValueError):
            return self._fail(key, f"{label} must be a whole number.")
        if minimum is not None and number < minimum:
            return self._fail(key, f"{label} must be at least {minimum}.")
        if maximum is not None and number > maximum:
            return self._fail(key, f"{label} must be at most {maximum}.")
        self.values[key] = number
        return number

    def number(self, key, label=None, required=True, minimum=None, maximum=None, default=None):
        label = label or key.replace("_", " ").capitalize()
        value = self._raw(key)
        if value in (None, ""):
            if required:
                return self._fail(key, f"{label} is required.")
            self.values[key] = default
            return default
        try:
            if isinstance(value, bool):
                raise ValueError
            number = float(value)
            if number != number or number in (float("inf"), float("-inf")):
                raise ValueError
        except (TypeError, ValueError):
            return self._fail(key, f"{label} must be a number.")
        if minimum is not None and number < minimum:
            return self._fail(key, f"{label} must be at least {minimum}.")
        if maximum is not None and number > maximum:
            return self._fail(key, f"{label} must be at most {maximum}.")
        self.values[key] = number
        return number

    def date(self, key, label=None, required=True):
        label = label or key.replace("_", " ").capitalize()
        value = self._raw(key)
        if value in (None, ""):
            if required:
                return self._fail(key, f"{label} is required.")
            self.values[key] = None
            return None
        if not isinstance(value, str) or not DATE_RE.match(value):
            return self._fail(key, f"{label} must be a date (YYYY-MM-DD).")
        try:
            date.fromisoformat(value)
        except ValueError:
            return self._fail(key, f"{label} is not a real calendar date.")
        self.values[key] = value
        return value

    def time(self, key, label=None, required=True):
        label = label or key.replace("_", " ").capitalize()
        value = self._raw(key)
        if value in (None, ""):
            if required:
                return self._fail(key, f"{label} is required.")
            self.values[key] = None
            return None
        if isinstance(value, str) and len(value) == 8:  # tolerate HH:MM:SS
            value = value[:5]
        if not isinstance(value, str) or not TIME_RE.match(value):
            return self._fail(key, f"{label} must be a time (HH:MM).")
        try:
            dtime.fromisoformat(value)
        except ValueError:
            return self._fail(key, f"{label} is not a valid time.")
        self.values[key] = value
        return value

    def url(self, key, label=None, required=False):
        value = self.text(key, label or "Link", required=required, max_len=300)
        if value and not re.match(r"^https?://\S+$", value):
            self.values.pop(key, None)
            return self._fail(key, "Enter a link starting with http:// or https://.")
        return value

    def password(self, key="password", label="Password", required=True):
        value = self.data.get(key)
        if value in (None, ""):
            if required:
                return self._fail(key, f"{label} is required.")
            return None
        if not isinstance(value, str) or len(value) < 8:
            return self._fail(key, f"{label} must be at least 8 characters.")
        if len(value) > 128:
            return self._fail(key, f"{label} must be at most 128 characters.")
        if not (re.search(r"[A-Za-z]", value) and re.search(r"\d", value)):
            return self._fail(key, f"{label} must contain letters and numbers.")
        self.values[key] = value
        return value

    def fail(self, key, message):
        self._fail(key, message)

    def done(self):
        if self.errors:
            raise ApiError("Please correct the highlighted fields.", 422, self.errors)
        return self.values


# ------------------------------------------------------------ pagination ----
def page_args():
    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1
    try:
        per_page = int(request.args.get("per_page", Config.PER_PAGE_DEFAULT))
    except ValueError:
        per_page = Config.PER_PAGE_DEFAULT
    per_page = max(1, min(per_page, Config.PER_PAGE_MAX))
    return page, per_page


def paged(conn, base_sql, params, order_by, count_sql=None):
    """Run a paginated query. `base_sql` is a SELECT without ORDER BY/LIMIT."""
    page, per_page = page_args()
    if count_sql is None:
        count_sql = f"SELECT COUNT(*) FROM ({base_sql})"
    total = conn.execute(count_sql, params).fetchone()[0]
    rows = conn.execute(
        f"{base_sql} ORDER BY {order_by} LIMIT ? OFFSET ?",
        (*params, per_page, (page - 1) * per_page),
    ).fetchall()
    return {
        "items": [dict(r) for r in rows],
        "page": page,
        "per_page": per_page,
        "total": total,
        "pages": max(1, -(-total // per_page)),
    }


def like(term):
    """Build a safe LIKE pattern (pair it with ESCAPE '\\')."""
    term = (term or "").strip()
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def rows_to_dicts(rows):
    return [dict(r) for r in rows]



def log_history(conn, entity, entity_id, action, actor_id=None, detail=None):
    conn.execute(
        "INSERT INTO history_log (entity, entity_id, action, actor_id, detail, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (entity, entity_id, action, actor_id, detail, utc_now()),
    )


def notify(conn, user_id, title, message, kind="info", link=None):
    conn.execute(
        "INSERT INTO notifications (user_id, title, message, kind, link, is_read, created_at) "
        "VALUES (?, ?, ?, ?, ?, 0, ?)",
        (user_id, title, message, kind, link, utc_now()),
    )


def fmt_time_range(slot_date, start, end):
    return f"{slot_date} {start}–{end}"
