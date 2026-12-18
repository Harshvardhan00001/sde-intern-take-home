from datetime import datetime
from typing import Any

from app.repositories.json_repository import JsonRepository
from app.schemas.common import CallerContext
from app.security.authorization import authorize_student_access
from app.utils.datetime_utils import parse_iso_datetime


def project_session(session: dict[str, Any]) -> dict[str, Any]:
    """Project a session record to the family-safe API response shape."""
    start_dt = parse_iso_datetime(session["start"])
    summary = session.get("summary_for_family") or None
    return {
        "session_id": session["session_id"],
        "student_id": session["student_id"],
        "type": session["type"],
        "mentor_name": session["mentor_name"],
        "start": start_dt.isoformat(),
        "duration_min": session["duration_min"],
        "status": session["status"],
        "summary": summary,
    }


def list_sessions(
    caller: CallerContext,
    student_id: str,
    status: str | None,
    repo: JsonRepository,
) -> dict[str, Any]:
    """Return sessions for an authorized student, filtered by upcoming/past if requested."""
    student = authorize_student_access(caller, student_id, repo)
    target_id = student["student_id"].upper()
    now_dt = parse_iso_datetime(repo.read_meta()["now"])

    matched: list[tuple[datetime, dict[str, Any]]] = []
    for session in repo.read_sessions():
        if session["student_id"].strip().upper() != target_id:
            continue

        start_dt = parse_iso_datetime(session["start"])
        raw_status = session.get("status", "")

        if status == "upcoming":
            if not (start_dt >= now_dt and raw_status == "scheduled"):
                continue
        elif status == "past":
            if not (start_dt < now_dt or raw_status == "completed"):
                continue

        matched.append((start_dt, session))

    matched.sort(key=lambda pair: (pair[0], pair[1]["session_id"]))
    return {"sessions": [project_session(item) for _, item in matched]}
