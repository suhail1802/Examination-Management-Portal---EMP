
import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def _env(name, default):
    return os.environ.get(name, default)


class Config:
    SECRET_KEY = _env("EMP_SECRET_KEY", "change-me-in-production-emp-secret")
    TOKEN_MAX_AGE_SECONDS = int(_env("EMP_TOKEN_MAX_AGE", str(60 * 60 * 12)))  # 12 hours
    DATABASE_PATH = _env("EMP_DATABASE_PATH", os.path.join(BASE_DIR, "instance", "emp.sqlite3"))
    EXPORT_DIR = _env("EMP_EXPORT_DIR", os.path.join(BASE_DIR, "instance", "exports"))
    REPORT_DIR = _env("EMP_REPORT_DIR", os.path.join(BASE_DIR, "instance", "reports"))
    OUTBOX_DIR = _env("EMP_OUTBOX_DIR", os.path.join(BASE_DIR, "instance", "outbox"))

    
    ADMIN_NAME = _env("EMP_ADMIN_NAME", "System Administrator")
    ADMIN_EMAIL = _env("EMP_ADMIN_EMAIL", "admin@emp.local")
    ADMIN_PASSWORD = _env("EMP_ADMIN_PASSWORD", "Admin@123")

    
    REDIS_URL = _env("EMP_REDIS_URL", "redis://localhost:6379/0")
    CELERY_BROKER_URL = _env("EMP_CELERY_BROKER_URL", "redis://localhost:6379/1")
    CELERY_RESULT_BACKEND = _env("EMP_CELERY_RESULT_BACKEND", "redis://localhost:6379/2")
    CACHE_PREFIX = "emp:"
    CACHE_TTL_EXAMS = int(_env("EMP_CACHE_TTL_EXAMS", "120"))
    CACHE_TTL_SCHEDULE = int(_env("EMP_CACHE_TTL_SCHEDULE", "60"))
    CACHE_TTL_RUBRICS = int(_env("EMP_CACHE_TTL_RUBRICS", "300"))
    
    TASK_INLINE_FALLBACK = _env("EMP_TASK_INLINE_FALLBACK", "1") == "1"

   
    TIMEZONE = _env("EMP_TIMEZONE", "Asia/Kolkata")
    DAILY_REMINDER_HOUR = int(_env("EMP_DAILY_REMINDER_HOUR", "8"))
    DAILY_REMINDER_MINUTE = int(_env("EMP_DAILY_REMINDER_MINUTE", "0"))
    REMINDER_LOOKAHEAD_DAYS = int(_env("EMP_REMINDER_LOOKAHEAD_DAYS", "1"))  # today + N days
    MONTHLY_REPORT_HOUR = int(_env("EMP_MONTHLY_REPORT_HOUR", "7"))

    
    SMTP_HOST = _env("EMP_SMTP_HOST", "")
    SMTP_PORT = int(_env("EMP_SMTP_PORT", "587"))
    SMTP_USER = _env("EMP_SMTP_USER", "")
    SMTP_PASSWORD = _env("EMP_SMTP_PASSWORD", "")
    SMTP_USE_TLS = _env("EMP_SMTP_USE_TLS", "1") == "1"
    MAIL_FROM = _env("EMP_MAIL_FROM", "no-reply@emp.local")
    GCHAT_WEBHOOK_URL = _env("EMP_GCHAT_WEBHOOK_URL", "")  # Google Chat incoming webhook

    
    PER_PAGE_DEFAULT = 10
    PER_PAGE_MAX = 100
    EXAM_TYPES = ("Viva", "Practical", "Project Demo", "Assessment")
    EXAM_STATUSES = ("Draft", "Slot Creation", "Booking Open", "Closed", "Completed")


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret"
    ADMIN_EMAIL = "admin@emp.local"
    ADMIN_PASSWORD = "Admin@123"
