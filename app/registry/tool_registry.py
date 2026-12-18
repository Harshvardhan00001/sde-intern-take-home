from typing import Any

from pydantic import ValidationError

from app.core.errors import ErrorCode, ToolError
from app.registry.tool_definitions import TOOL_DEFINITIONS, ToolDefinition
from app.repositories.action_repository import ActionRepository
from app.repositories.json_repository import JsonRepository
from app.schemas.common import CallerContext


class ToolRegistry:
    """Centralized registry driving both tool discovery and execution."""

    def __init__(self, definitions: tuple[ToolDefinition, ...] = TOOL_DEFINITIONS) -> None:
        self._tools: dict[str, ToolDefinition] = {
            defn.name: defn for defn in definitions
        }

    def list_tools(self) -> list[dict[str, Any]]:
        """Return machine-readable metadata and JSON schemas for all tools."""
        return [
            {
                "name": defn.name,
                "description": defn.description,
                "parameters": defn.json_schema(),
            }
            for defn in self._tools.values()
        ]

    def get(self, tool_name: str) -> ToolDefinition:
        defn = self._tools.get(tool_name)
        if defn is None:
            raise ToolError(
                ErrorCode.NOT_FOUND, f"Unknown tool '{tool_name}'."
            )
        return defn

    def execute(
        self,
        tool_name: str,
        caller: CallerContext,
        raw_args: dict[str, Any],
        json_repo: JsonRepository,
        action_repo: ActionRepository,
    ) -> dict[str, Any]:
        """Validate tool arguments and invoke the registered handler."""
        defn = self.get(tool_name)
        try:
            validated_args = defn.args_model.model_validate(raw_args)
        except ValidationError as exc:
            first = exc.errors()[0]
            loc = ".".join(str(part) for part in first.get("loc", ()))
            msg = first.get("msg", "Invalid argument.")
            detail = f"Invalid argument '{loc}': {msg}" if loc else msg
            raise ToolError(ErrorCode.INVALID_REQUEST, detail) from exc

        return defn.handler(caller, validated_args, json_repo, action_repo)
