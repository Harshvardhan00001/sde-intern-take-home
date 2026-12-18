from typing import Any

from app.core.errors import ErrorCode, ToolError
from app.repositories.json_repository import JsonRepository
from app.schemas.common import CallerContext
from app.security.authorization import authorize_student_access


def get_roadmap(
    caller: CallerContext, student_id: str, repo: JsonRepository
) -> dict[str, Any]:
    """Return a student's roadmap after validating access permissions."""
    student = authorize_student_access(caller, student_id, repo)
    target_id = student["student_id"].upper()

    roadmap = next(
        (
            item
            for item in repo.read_roadmaps()
            if item["student_id"].strip().upper() == target_id
        ),
        None,
    )
    if roadmap is None:
        raise ToolError(
            ErrorCode.NOT_FOUND,
            f"No roadmap exists yet for student '{student['student_id']}'.",
        )

    return {
        "student_id": roadmap["student_id"],
        "updated_at": roadmap["updated_at"],
        "goals": roadmap["goals"],
    }
