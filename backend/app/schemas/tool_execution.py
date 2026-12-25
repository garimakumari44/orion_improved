from typing import Any

from pydantic import BaseModel


class ToolExecutionResult(BaseModel):
    """Standardized result returned by the legacy ToolExecutor."""

    tool_name: str
    success: bool
    data: Any
    latency: float
    error: str | None = None
