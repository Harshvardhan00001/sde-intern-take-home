from enum import Enum


class ErrorCode(str, Enum):
    """Allowed machine-readable error codes for tool responses."""

    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    INVALID_REQUEST = "invalid_request"
    NEEDS_CLARIFICATION = "needs_clarification"


ERROR_STATUS_MAP: dict[ErrorCode, int] = {
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.INVALID_REQUEST: 400,
    ErrorCode.NEEDS_CLARIFICATION: 400,
}


class ToolError(Exception):
    """Domain or validation error raised during tool execution."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = ERROR_STATUS_MAP[code]
