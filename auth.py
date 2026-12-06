
from functools import wraps

from flask import current_app, g, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from db import get_db
from utils import ApiError


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="emp-auth")


def make_token(user):
    return _serializer().dumps({
        "uid": user["id"],
        "role": user["role"],
        "pv": user["password_hash"][-10:],
    })


def _load_user_from_request():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise ApiError("Authentication required.", 401)
    token = header[7:].strip()
    try:
        payload = _serializer().loads(token, max_age=current_app.config["TOKEN_MAX_AGE_SECONDS"])
    except SignatureExpired:
        raise ApiError("Your session has expired. Please log in again.", 401)
    except BadSignature:
        raise ApiError("Invalid authentication token.", 401)
    user = get_db().execute("SELECT * FROM users WHERE id = ?", (payload.get("uid"),)).fetchone()
    if user is None or user["role"] != payload.get("role") or user["password_hash"][-10:] != payload.get("pv"):
        raise ApiError("Invalid authentication token.", 401)
    if user["status"] != "Active":
        raise ApiError("This account is inactive. Contact the administrator.", 403)
    return user


def login_required(*roles):
    """Decorator: require a valid token, optionally restricted to given roles."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = _load_user_from_request()
            if roles and user["role"] not in roles:
                raise ApiError("You do not have permission to do that.", 403)
            g.user = user
            return view(*args, **kwargs)
        return wrapper
    return decorator


def user_public(user, conn=None):
    """Safe-to-send view of a user row (never includes the password hash)."""
    data = {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
        "phone": user["phone"],
        "status": user["status"],
    }
    conn = conn or get_db()
    if user["role"] == "student":
        prof = conn.execute("SELECT roll_number, program, year_of_study FROM student_profiles WHERE user_id = ?",
                            (user["id"],)).fetchone()
        data.update(dict(prof) if prof else {"roll_number": None, "program": None, "year_of_study": None})
    elif user["role"] == "examiner":
        prof = conn.execute("SELECT department, contact_details, designation FROM examiner_profiles WHERE user_id = ?",
                            (user["id"],)).fetchone()
        data.update(dict(prof) if prof else {"department": None, "contact_details": None, "designation": None})
    return data
