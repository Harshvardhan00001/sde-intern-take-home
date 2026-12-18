from typing import Any
from app.core.errors import ErrorCode


def success_response(data: dict[str, Any]) -> dict[str, Any]:
    """Build the standardized success envelope."""
    return {"ok": True, "data": data}


def error_response(code: ErrorCode, message: str) -> dict[str, Any]:
    """Build the standardized error envelope."""
    return {
        "ok": False,
        "error": {
            "code": code.value,
            "message": message,
        },
    }
