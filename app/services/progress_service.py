from datetime import date
from typing import Any

from app.core.errors import ErrorCode, ToolError
from app.repositories.json_repository import JsonRepository
from app.schemas.common import CallerContext
from app.security.authorization import authorize_student_access
from app.utils.datetime_utils import parse_date_flexible, parse_iso_date_strict


def get_progress(
    caller: CallerContext,
    student_id: str,
    from_date_str: str | None,
    to_date_str: str | None,
    repo: JsonRepository,
) -> dict[str, Any]:
    """Return dated progress entries for an authorized student within an optional inclusive range."""
    student = authorize_student_access(caller, student_id, repo)
    target_id = student["student_id"].upper()

    from_date = (
        parse_iso_date_strict(from_date_str, "from")
        if from_date_str is not None
        else None
    )
    to_date = (
        parse_iso_date_strict(to_date_str, "to")
        if to_date_str is not None
        else None
    )

    if from_date is not None and to_date is not None and from_date > to_date:
        raise ToolError(
            ErrorCode.INVALID_REQUEST,
            "'from' date must not be later than 'to' date.",
        )

    matched: list[tuple[date, dict[str, Any]]] = []
    for entry in repo.read_progress():
        if entry["student_id"].strip().upper() != target_id:
            continue
        entry_date = parse_date_flexible(entry["date"])
        if from_date is not None and entry_date < from_date:
            continue
        if to_date is not None and entry_date > to_date:
            continue
        matched.append((entry_date, entry))

    matched.sort(key=lambda pair: (pair[0], pair[1]["log_id"]))
    entries = [
        {
            "log_id": item["log_id"],
            "student_id": student["student_id"],
            "date": entry_date.isoformat(),
            "text": item["text"],
        }
        for entry_date, item in matched
    ]
    return {"entries": entries}
