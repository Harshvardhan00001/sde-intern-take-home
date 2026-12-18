from datetime import timedelta
from typing import Any

from app.core.errors import ErrorCode, ToolError
from app.repositories.action_repository import ActionRepository
from app.repositories.json_repository import JsonRepository
from app.schemas.common import CallerContext
from app.security.authorization import (
    authorize_session_access,
    authorize_student_access,
)
from app.services.session_service import project_session
from app.utils.datetime_utils import is_winter_break, parse_iso_datetime

MIN_RESCHEDULE_NOTICE = timedelta(hours=12)
MAX_RESCHEDULES_PER_MONTH = 3


def reschedule_session(
    caller: CallerContext,
    session_id: str,
    new_datetime_str: str,
    json_repo: JsonRepository,
    action_repo: ActionRepository,
) -> dict[str, Any]:
    """Reschedule an eligible upcoming session if all scheduling constraints pass."""
    with json_repo.lock:
        session, _ = authorize_session_access(caller, session_id, json_repo)
        new_dt = parse_iso_datetime(new_datetime_str)

        raw_status = session.get("status")
        if raw_status == "completed":
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                "Completed sessions cannot be rescheduled.",
            )
        if raw_status == "cancelled":
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                "Cancelled sessions cannot be rescheduled.",
            )
        if raw_status != "scheduled":
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                f"Session with status '{raw_status}' cannot be rescheduled.",
            )

        now_dt = parse_iso_datetime(json_repo.read_meta()["now"])
        current_start = parse_iso_datetime(session["start"])

        if current_start <= now_dt:
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                "Past sessions cannot be rescheduled.",
            )
        if current_start - now_dt < MIN_RESCHEDULE_NOTICE:
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                "Sessions can only be rescheduled with at least 12 hours' notice before their scheduled start time.",
            )

        if new_dt <= now_dt:
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                "New session datetime must be in the future.",
            )
        if new_dt - now_dt < MIN_RESCHEDULE_NOTICE:
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                "New session datetime must be at least 12 hours from the current time.",
            )
        if new_dt == current_start:
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                "New session datetime is the same as the current scheduled time.",
            )

        new_end = new_dt + timedelta(minutes=session["duration_min"])
        last_session_instant = (
            new_end - timedelta(microseconds=1) if new_end > new_dt else new_dt
        )
        if is_winter_break(new_dt) or is_winter_break(last_session_instant):
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                "No sessions can be scheduled during the winter break (30 December to 3 January).",
            )

        student_id = session["student_id"]
        monthly_count = action_repo.count_reschedules_in_month(
            student_id, now_dt.year, now_dt.month
        )
        if monthly_count >= MAX_RESCHEDULES_PER_MONTH:
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                f"Monthly reschedule limit of {MAX_RESCHEDULES_PER_MONTH} reschedules per month has been reached for this student.",
            )

        for other in json_repo.read_sessions():
            if other["session_id"] == session["session_id"]:
                continue
            if other.get("status") != "scheduled":
                continue

            other_start = parse_iso_datetime(other["start"])
            other_end = other_start + timedelta(minutes=other["duration_min"])
            if new_dt < other_end and other_start < new_end:
                if other["student_id"] == student_id:
                    raise ToolError(
                        ErrorCode.INVALID_REQUEST,
                        "The requested time conflicts with another scheduled session for this student.",
                    )
                if other.get("mentor_id") == session.get("mentor_id"):
                    raise ToolError(
                        ErrorCode.INVALID_REQUEST,
                        "The requested time conflicts with another scheduled session for this mentor.",
                    )

        updated = json_repo.update_session_start(
            session["session_id"], new_dt.isoformat()
        )
        if updated is None:
            raise ToolError(
                ErrorCode.NOT_FOUND,
                f"Session '{session['session_id']}' was not found.",
            )

        action_repo.append_action(
            {
                "action": "reschedule_session",
                "timestamp": now_dt.isoformat(),
                "caller_id": caller.caller_id,
                "role": caller.role.value,
                "student_id": student_id,
                "session_id": session["session_id"],
                "old_start": current_start.isoformat(),
                "new_start": new_dt.isoformat(),
            }
        )
        return {"session": project_session(updated)}


def escalate_to_coach(
    caller: CallerContext,
    student_id: str,
    reason: str,
    summary: str,
    json_repo: JsonRepository,
    action_repo: ActionRepository,
) -> dict[str, Any]:
    """Create and log a coach escalation task for an authorized student."""
    if not reason.strip():
        raise ToolError(
            ErrorCode.INVALID_REQUEST, "reason must be a non-empty string."
        )
    if not summary.strip():
        raise ToolError(
            ErrorCode.INVALID_REQUEST, "summary must be a non-empty string."
        )

    with json_repo.lock:
        student = authorize_student_access(caller, student_id, json_repo)
        now_dt = parse_iso_datetime(json_repo.read_meta()["now"])
        task_id = action_repo.next_sequence_id("escalate_to_coach", "T")

        action_repo.append_action(
            {
                "action": "escalate_to_coach",
                "timestamp": now_dt.isoformat(),
                "caller_id": caller.caller_id,
                "role": caller.role.value,
                "task_id": task_id,
                "student_id": student["student_id"],
                "coach_id": student["coach_id"],
                "reason": reason.strip(),
                "summary": summary.strip(),
            }
        )

        return {
            "task": {
                "task_id": task_id,
                "student_id": student["student_id"],
                "coach_id": student["coach_id"],
                "reason": reason.strip(),
            }
        }


def log_feedback(
    caller: CallerContext,
    student_id: str,
    text: str,
    json_repo: JsonRepository,
    action_repo: ActionRepository,
) -> dict[str, Any]:
    """Record feedback or a complaint for an authorized student in the action log."""
    if not text.strip():
        raise ToolError(
            ErrorCode.INVALID_REQUEST, "text must be a non-empty string."
        )

    with json_repo.lock:
        student = authorize_student_access(caller, student_id, json_repo)
        now_dt = parse_iso_datetime(json_repo.read_meta()["now"])
        feedback_id = action_repo.next_sequence_id("log_feedback", "FB")

        action_repo.append_action(
            {
                "action": "log_feedback",
                "timestamp": now_dt.isoformat(),
                "caller_id": caller.caller_id,
                "role": caller.role.value,
                "feedback_id": feedback_id,
                "student_id": student["student_id"],
                "text": text.strip(),
            }
        )

        return {
            "feedback": {
                "feedback_id": feedback_id,
                "student_id": student["student_id"],
            }
        }
