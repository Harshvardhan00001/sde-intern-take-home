from typing import Any

from app.core.errors import ErrorCode, ToolError
from app.repositories.json_repository import JsonRepository
from app.schemas.common import CallerContext, Role


def _normalize_id(value: str) -> str:
    return value.strip().upper()


def verify_identity(
    caller_id: str, role: Role, repo: JsonRepository
) -> CallerContext:
    """Verify caller existence and ensure the claimed role matches the dataset."""
    if not isinstance(caller_id, str) or not caller_id.strip():
        raise ToolError(
            ErrorCode.INVALID_REQUEST, "caller_id must be a non-empty string."
        )

    normalized_id = _normalize_id(caller_id)

    if role == Role.TEEN:
        record = _find_by_id(repo.read_students(), "student_id", normalized_id)
    elif role == Role.PARENT:
        record = _find_by_id(repo.read_parents(), "parent_id", normalized_id)
    elif role == Role.COACH:
        record = _find_by_id(repo.read_coaches(), "coach_id", normalized_id)
    else:
        raise ToolError(
            ErrorCode.INVALID_REQUEST,
            f"Unsupported role '{role}'. Must be one of: teen, parent, coach.",
        )

    if record is None:
        raise ToolError(
            ErrorCode.FORBIDDEN,
            "Caller identity could not be verified for the specified role.",
        )

    return CallerContext(caller_id=normalized_id, role=role)


def _find_by_id(
    records: list[dict[str, Any]], key: str, target_id: str
) -> dict[str, Any] | None:
    for item in records:
        if str(item.get(key, "")).strip().upper() == target_id:
            return item
    return None
