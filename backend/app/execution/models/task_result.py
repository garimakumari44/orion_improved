from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class TaskResult:
    """
    Result of executing a single task.

    Produced by the Worker after delegating execution
    to the AgentManager.
    """

    task_id: str

    success: bool

    execution_id: Optional[str] = None

    trace_id: Optional[str] = None

    output: Any = None

    error: Optional[str] = None

    started_at: Optional[datetime] = None

    completed_at: Optional[datetime] = None

    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def duration(self) -> Optional[float]:
        """
        Execution duration in seconds.
        """
        if self.started_at and self.completed_at:
            return (
                self.completed_at - self.started_at
            ).total_seconds()

        return None

    def to_dict(self) -> Dict[str, Any]:
        """
        Serialize the canonical task result.

        Datetime values are converted to ISO-8601 strings.
        Output and metadata are preserved without modification.
        """
        return {
            "task_id": self.task_id,
            "success": self.success,
            "execution_id": self.execution_id,
            "trace_id": self.trace_id,
            "output": self.output,
            "error": self.error,
            "started_at": (
                self.started_at.isoformat()
                if self.started_at is not None
                else None
            ),
            "completed_at": (
                self.completed_at.isoformat()
                if self.completed_at is not None
                else None
            ),
            "duration": self.duration,
            "metadata": self.metadata,
        }
