from typing import Any

from fastapi import APIRouter, Depends

from app.api.dependencies import (
    get_action_repository,
    get_json_repository,
    get_tool_registry,
)
from app.core.response import success_response
from app.registry.tool_registry import ToolRegistry
from app.repositories.action_repository import ActionRepository
from app.repositories.json_repository import JsonRepository
from app.schemas.common import ToolExecutionRequest
from app.security.identity import verify_identity

router = APIRouter()


@router.get("/health")
def health_check() -> dict[str, Any]:
    """Liveness check endpoint."""
    return success_response({"status": "healthy"})


@router.get("/tools")
def list_tools(
    registry: ToolRegistry = Depends(get_tool_registry),
) -> dict[str, Any]:
    """Return all registered tool definitions and JSON argument schemas."""
    return {"tools": registry.list_tools()}


@router.post("/tools/{tool_name}")
def execute_tool(
    tool_name: str,
    payload: ToolExecutionRequest,
    json_repo: JsonRepository = Depends(get_json_repository),
    action_repo: ActionRepository = Depends(get_action_repository),
    registry: ToolRegistry = Depends(get_tool_registry),
) -> dict[str, Any]:
    """Verify caller identity and execute the requested tool."""
    # Check tool existence first or verify caller identity first?
    # Verifying caller identity first ensures unauthenticated callers cannot probe tools.
    caller = verify_identity(payload.caller_id, payload.role, json_repo)
    data = registry.execute(
        tool_name=tool_name,
        caller=caller,
        raw_args=payload.args,
        json_repo=json_repo,
        action_repo=action_repo,
    )
    return success_response(data)


@router.post("/reset")
def reset_environment(
    json_repo: JsonRepository = Depends(get_json_repository),
    action_repo: ActionRepository = Depends(get_action_repository),
) -> dict[str, Any]:
    """Restore original datasets and clear the action log."""
    with json_repo.lock:
        json_repo.reset_data()
        action_repo.clear_actions()
    return success_response({"status": "reset"})
