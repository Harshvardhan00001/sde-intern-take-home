from fastapi import Request

from app.registry.tool_registry import ToolRegistry
from app.repositories.action_repository import ActionRepository
from app.repositories.json_repository import JsonRepository


def get_json_repository(request: Request) -> JsonRepository:
    return request.app.state.json_repository


def get_action_repository(request: Request) -> ActionRepository:
    return request.app.state.action_repository


def get_tool_registry(request: Request) -> ToolRegistry:
    return request.app.state.tool_registry
