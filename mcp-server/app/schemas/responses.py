from typing import Any

from pydantic import BaseModel, Field


class ToolError(BaseModel):
    ok: bool = False
    status_code: int
    error: str
    hint: str | None = None


class ToolResult(BaseModel):
    ok: bool = True
    data: dict[str, Any] = Field(default_factory=dict)
