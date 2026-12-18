from typing import Any

from app.core.errors import ErrorCode, ToolError
from app.repositories.json_repository import JsonRepository
from app.schemas.common import CallerContext, Role


def _normalize_id(value: str) -> str:
    return value.strip().upper()


def _find_student(student_id: str, repo: JsonRepository) -> dict[str, Any] | None:
    normalized = _normalize_id(student_id)
    for student in repo.read_students():
        if _normalize_id(student["student_id"]) == normalized:
            return student
    return None


def _allowed_student_ids(caller: CallerContext, repo: JsonRepository) -> set[str]:
    if caller.role == Role.TEEN:
        return {caller.caller_id}

    if caller.role == Role.PARENT:
        for parent in repo.read_parents():
            if _normalize_id(parent["parent_id"]) == caller.caller_id:
                return {_normalize_id(sid) for sid in parent.get("student_ids", [])}
        return set()

    if caller.role == Role.COACH:
        for coach in repo.read_coaches():
            if _normalize_id(coach["coach_id"]) == caller.caller_id:
                return {_normalize_id(sid) for sid in coach.get("student_ids", [])}
        return set()

    return set()


def can_access_student(
    caller: CallerContext, student_id: str, repo: JsonRepository
) -> bool:
    """Return True if the verified caller is authorized to access student_id."""
    normalized_student_id = _normalize_id(student_id)
    student = _find_student(normalized_student_id, repo)
    if student is None:
        return False

    allowed_ids = _allowed_student_ids(caller, repo)
    if normalized_student_id not in allowed_ids:
        return False

    if caller.role == Role.TEEN:
        return _normalize_id(student["student_id"]) == caller.caller_id
    if caller.role == Role.PARENT:
        parent_ids = {_normalize_id(pid) for pid in student.get("parent_ids", [])}
        return caller.caller_id in parent_ids
    if caller.role == Role.COACH:
        return _normalize_id(student.get("coach_id", "")) == caller.caller_id
    return False


def get_accessible_students(
    caller: CallerContext, repo: JsonRepository
) -> list[dict[str, Any]]:
    """Return all student records the verified caller is authorized to access."""
    return [
        student
        for student in repo.read_students()
        if can_access_student(caller, student["student_id"], repo)
    ]


def authorize_student_access(
    caller: CallerContext, student_id: str, repo: JsonRepository
) -> dict[str, Any]:
    """Validate student existence and enforce caller authorization."""
    if not isinstance(student_id, str) or not student_id.strip():
        raise ToolError(
            ErrorCode.INVALID_REQUEST, "student_id must be a non-empty string."
        )

    normalized_id = _normalize_id(student_id)
    student = _find_student(normalized_id, repo)
    if student is None:
        raise ToolError(
            ErrorCode.NOT_FOUND, f"Student '{normalized_id}' was not found."
        )

    if not can_access_student(caller, normalized_id, repo):
        raise ToolError(
            ErrorCode.FORBIDDEN,
            "Caller is not authorized to access this student.",
        )

    return student


def authorize_session_access(
    caller: CallerContext, session_id: str, repo: JsonRepository
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate session existence, resolve its student, and enforce authorization."""
    if not isinstance(session_id, str) or not session_id.strip():
        raise ToolError(
            ErrorCode.INVALID_REQUEST, "session_id must be a non-empty string."
        )

    normalized_session_id = _normalize_id(session_id)
    session = next(
        (
            item
            for item in repo.read_sessions()
            if _normalize_id(item["session_id"]) == normalized_session_id
        ),
        None,
    )
    if session is None:
        raise ToolError(
            ErrorCode.NOT_FOUND, f"Session '{normalized_session_id}' was not found."
        )

    student = authorize_student_access(caller, session["student_id"], repo)
    return session, student
