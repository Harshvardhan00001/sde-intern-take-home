from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import router
from app.core.config import Settings
from app.core.errors import ErrorCode, ToolError
from app.core.response import error_response
from app.registry.tool_registry import ToolRegistry
from app.repositories.action_repository import ActionRepository
from app.repositories.json_repository import JsonRepository


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    resolved_settings = settings or Settings.from_env()
    json_repo = JsonRepository(resolved_settings)
    action_repo = ActionRepository(json_repo)
    registry = ToolRegistry()

    application = FastAPI(
        title="Alcovia AI Assistant Tool Layer",
        version="1.0.0",
        description="Authorized, deterministic tool-execution layer for Alcovia's AI assistant.",
    )
    application.state.settings = resolved_settings
    application.state.json_repository = json_repo
    application.state.action_repository = action_repo
    application.state.tool_registry = registry

    @application.exception_handler(ToolError)
    async def handle_tool_error(_request: Request, exc: ToolError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_response(exc.code, exc.message),
        )

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = exc.errors()
        if errors:
            first = errors[0]
            loc = ".".join(str(part) for part in first.get("loc", ()) if part != "body")
            msg = first.get("msg", "Invalid request payload.")
            detail = f"Invalid '{loc}': {msg}" if loc else msg
        else:
            detail = "Invalid request payload."
        return JSONResponse(
            status_code=400,
            content=error_response(ErrorCode.INVALID_REQUEST, detail),
        )

    @application.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code = ErrorCode.NOT_FOUND if exc.status_code == 404 else ErrorCode.INVALID_REQUEST
        return JSONResponse(
            status_code=exc.status_code,
            content=error_response(code, str(exc.detail)),
        )

    @application.exception_handler(Exception)
    async def handle_unexpected_error(
        _request: Request, _exc: Exception
    ) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content=error_response(
                ErrorCode.INVALID_REQUEST, "An unexpected internal error occurred."
            ),
        )

    application.include_router(router)
    return application


app = create_app()
