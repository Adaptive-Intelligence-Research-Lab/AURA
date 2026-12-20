"""
Task Model — AURA-010

Represents a unit of scheduled work for the Agent Scheduler.

A Task is a node in an execution graph. Each edge is an explicit
dependency declared through `depends_on`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any
from uuid import UUID, uuid4


class TaskPriority(int, Enum):
    """
    Scheduling priority (AURA-010 §8).

    Higher values execute first when dependencies allow.
    """
    LOW = 10
    NORMAL = 50
    HIGH = 100
    CRITICAL = 200


class FailureClass(str, Enum):
    """
    Classification of a task failure (AURA-010 §11).
    """
    TRANSIENT = "transient"
    RECOVERABLE = "recoverable"
    PERMANENT = "permanent"


@dataclass
class TaskResult:
    """
    Outcome of a completed task.
    """
    success: bool = True
    output: Any = None
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Task:
    """
    An executable unit of work.

    Tasks SHALL declare their dependencies explicitly. A task whose
    dependencies are unmet SHALL NOT be scheduled.
    """
    name: str
    agent: str = "default"
    payload: dict[str, Any] = field(default_factory=dict)
    priority: TaskPriority = TaskPriority.NORMAL
    depends_on: list[UUID] = field(default_factory=list)
    max_retries: int = 0
    timeout_ms: int = 30000
    metadata: dict[str, Any] = field(default_factory=dict)

    id: UUID = field(default_factory=uuid4)
    correlation_id: UUID = field(default_factory=uuid4)
    state: str = "created"
    attempts: int = 0
    result: TaskResult | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def fail(self, error: str, failure_class: FailureClass = FailureClass.PERMANENT) -> None:
        """Record a failure against the task."""
        self.result = TaskResult(
            success=False,
            error=error,
            metadata={"failure_class": failure_class.value},
        )
