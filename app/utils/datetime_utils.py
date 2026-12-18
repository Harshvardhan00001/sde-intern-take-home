import re
from datetime import date, datetime, timedelta, timezone

from app.core.errors import ErrorCode, ToolError

IST = timezone(timedelta(hours=5, minutes=30))
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_iso_datetime(value: str, default_tz: timezone = IST) -> datetime:
    """Parse an ISO-8601 datetime string and normalize it to the target timezone."""
    if not isinstance(value, str) or not value.strip():
        raise ToolError(
            ErrorCode.INVALID_REQUEST,
            "Datetime must be a non-empty ISO-8601 string.",
        )

    cleaned = value.strip()
    if _DATE_ONLY_RE.match(cleaned):
        raise ToolError(
            ErrorCode.NEEDS_CLARIFICATION,
            "Please provide both a date and a time in ISO-8601 format (for example, 2026-12-28T17:30:00+05:30).",
        )

    if "T" not in cleaned and " " not in cleaned:
        raise ToolError(
            ErrorCode.INVALID_REQUEST,
            f"Invalid datetime format '{value}'. Expected ISO-8601 datetime (for example, 2026-12-28T17:30:00+05:30).",
        )

    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ToolError(
            ErrorCode.INVALID_REQUEST,
            f"Invalid datetime format '{value}'. Expected ISO-8601 datetime (for example, 2026-12-28T17:30:00+05:30).",
        ) from exc

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=default_tz)
    return parsed.astimezone(default_tz)


def parse_iso_date_strict(value: str, field_name: str = "date") -> date:
    """Parse a strict YYYY-MM-DD date string."""
    if not isinstance(value, str) or not _DATE_ONLY_RE.match(value.strip()):
        raise ToolError(
            ErrorCode.INVALID_REQUEST,
            f"Invalid '{field_name}' format '{value}'. Expected YYYY-MM-DD.",
        )
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ToolError(
            ErrorCode.INVALID_REQUEST,
            f"Invalid '{field_name}' date '{value}'. Expected YYYY-MM-DD.",
        ) from exc


def parse_date_flexible(value: str) -> date:
    """Parse dataset dates in either YYYY-MM-DD or DD/MM/YYYY format."""
    cleaned = value.strip()
    try:
        return date.fromisoformat(cleaned)
    except ValueError:
        return datetime.strptime(cleaned, "%d/%m/%Y").date()


def is_winter_break(dt: datetime) -> bool:
    """Return True if the date in IST falls within 30 December to 3 January inclusive."""
    local_dt = dt.astimezone(IST)
    return (local_dt.month == 12 and local_dt.day >= 30) or (
        local_dt.month == 1 and local_dt.day <= 3
    )
