"""
Event Model — AURA-SPEC-003

Events represent immutable facts about runtime activity.
Every significant runtime state transition produces an event.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any
from uuid import UUID, uuid4


class EventType(str, Enum):
    """
    Canonical event types that the runtime publishes.

    These are the minimum events required by AURA v0.1, extended with
    the v0.2.0 Runtime Kernel vocabulary.
    """
    # Action lifecycle events
    ACTION_CREATED = "ActionCreated"
    ACTION_VALIDATED = "ActionValidated"
    ACTION_STARTED = "ActionStarted"
    ACTION_COMPLETED = "ActionCompleted"
    ACTION_FAILED = "ActionFailed"

    # Capability lifecycle events
    CAPABILITY_REGISTERED = "CapabilityRegistered"
    CAPABILITY_UNREGISTERED = "CapabilityUnregistered"

    # Runtime lifecycle events
    RUNTIME_STARTED = "RuntimeStarted"
    RUNTIME_STOPPED = "RuntimeStopped"

    # Session lifecycle events — AURA-008 §11
    SESSION_CREATED = "SessionCreated"
    SESSION_ACTIVATED = "SessionActivated"
    SESSION_SUSPENDED = "SessionSuspended"
    SESSION_RESUMED = "SessionResumed"
    SESSION_COMPLETED = "SessionCompleted"
    SESSION_ARCHIVED = "SessionArchived"
    SESSION_RECOVERED = "SessionRecovered"
    SESSION_TIMEOUT = "SessionTimeout"

    # Context lifecycle events — AURA-009 §11
    CONTEXT_BUILT = "ContextBuilt"
    CONTEXT_UPDATED = "ContextUpdated"
    CONTEXT_EXPIRED = "ContextExpired"

    # Task lifecycle events — AURA-010 §7
    TASK_CREATED = "TaskCreated"
    TASK_QUEUED = "TaskQueued"
    TASK_SCHEDULED = "TaskScheduled"
    TASK_STARTED = "TaskStarted"
    TASK_COMPLETED = "TaskCompleted"
    TASK_FAILED = "TaskFailed"
    TASK_CANCELLED = "TaskCancelled"

    # Resource lifecycle events — AURA-011 §8
    RESOURCE_ALLOCATED = "ResourceAllocated"
    RESOURCE_RELEASED = "ResourceReleased"
    RESOURCE_EXHAUSTED = "ResourceExhausted"

    # Governance events — AURA-012 §10
    POLICY_EVALUATED = "PolicyEvaluated"
    GOVERNANCE_DENIED = "GovernanceDenied"


@dataclass(frozen=True)
class Event:
    """
    An immutable fact representing something that occurred in the runtime.

    Events SHALL:
    - Have a unique Event ID
    - Declare an Event Type
    - Include a timestamp
    - Be immutable
    - Be serializable
    - Be versioned

    Events NEVER express commands or requests.
    """
    event_type: EventType
    source: str
    event_id: UUID = field(default_factory=uuid4)
    timestamp: datetime = field(
        default_factory=lambda: datetime.now(UTC)
    )
    correlation_id: UUID = field(default_factory=uuid4)
    payload: dict[str, Any] = field(default_factory=dict)
    schema_version: str = "1.0.0"

    def to_dict(self) -> dict[str, Any]:
        """Serialize event to dictionary."""
        return {
            "event_id": str(self.event_id),
            "event_type": self.event_type.value,
            "timestamp": self.timestamp.isoformat(),
            "correlation_id": str(self.correlation_id),
            "source": self.source,
            "payload": self.payload,
            "schema_version": self.schema_version,
        }