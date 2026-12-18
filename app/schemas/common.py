from dataclasses import dataclass
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Role(str, Enum):
    """Supported caller roles."""

    TEEN = "teen"
    PARENT = "parent"
    COACH = "coach"


@dataclass(frozen=True)
class CallerContext:
    """Verified caller identity and role."""

    caller_id: str
    role: Role


class ToolExecutionRequest(BaseModel):
    """Standard request envelope for POST /tools/{tool_name}."""

    model_config = ConfigDict(extra="forbid")

    caller_id: str = Field(..., min_length=1, description="Authenticated caller ID.")
    role: Role = Field(..., description="Caller role: teen, parent, or coach.")
    args: dict[str, Any] = Field(
        default_factory=dict, description="Tool-specific arguments."
    )
