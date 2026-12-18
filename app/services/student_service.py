from typing import Any

from app.repositories.json_repository import JsonRepository
from app.schemas.common import CallerContext
from app.security.authorization import get_accessible_students


def _clean_name(value: str) -> str:
    return " ".join(value.split())


def list_students(
    caller: CallerContext, name: str | None, repo: JsonRepository
) -> dict[str, Any]:
    """Return authorized students, optionally filtered by a case-insensitive name substring."""
    accessible = get_accessible_students(caller, repo)

    if name is not None and name.strip():
        needle = _clean_name(name).lower()
        accessible = [
            student
            for student in accessible
            if needle in _clean_name(student["name"]).lower()
        ]

    projected = [
        {
            "student_id": student["student_id"],
            "name": _clean_name(student["name"]),
            "grade": student["grade"],
            "coach_id": student["coach_id"],
            "status": student["status"],
        }
        for student in accessible
    ]
    return {"students": projected}
