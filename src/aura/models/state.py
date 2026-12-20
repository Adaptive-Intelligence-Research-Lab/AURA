"""
Runtime State Model — AURA-SPEC-009

Represents the lifecycle state of runtime entities.
State transitions are explicit and event-driven.
"""
from __future__ import annotations

from enum import Enum


class ActionState(str, Enum):
    """
    Lifecycle states for an Action.

    Transitions SHALL be explicit:
    CREATED -> VALIDATED -> QUEUED -> RUNNING -> COMPLETED/FAILED/CANCELLED
    """
    CREATED = "created"
    VALIDATED = "validated"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class KernelState(str, Enum):
    """
    Lifecycle states for the Runtime Kernel.

    CREATED -> INITIALIZING -> READY -> EXECUTING -> READY ->
    SHUTTING_DOWN -> STOPPED

    Failure during initialization -> INITIALIZATION_FAILED
    """
    CREATED = "created"
    INITIALIZING = "initializing"
    READY = "ready"
    EXECUTING = "executing"
    SHUTTING_DOWN = "shutting_down"
    STOPPED = "stopped"
    INITIALIZATION_FAILED = "initialization_failed"


class SessionState(str, Enum):
    """
    Lifecycle states for a Session — AURA-008 §6.

    Transitions SHALL be explicit:
    CREATED -> INITIALIZING -> ACTIVE -> SUSPENDED -> ACTIVE ->
    COMPLETED -> ARCHIVED

    An interrupted session may transition to RECOVERING before
    returning to ACTIVE.
    """
    CREATED = "created"
    INITIALIZING = "initializing"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    RECOVERING = "recovering"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class TaskState(str, Enum):
    """
    Lifecycle states for a Task — AURA-010 §7.

    Transitions SHALL be explicit:
    CREATED -> QUEUED -> SCHEDULED -> RUNNING -> COMPLETED

    RUNNING may transition to PAUSED, FAILED, or CANCELLED.
    """
    CREATED = "created"
    QUEUED = "queued"
    SCHEDULED = "scheduled"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ContextState(str, Enum):
    """
    Lifecycle states for a Context — AURA-009 §10.

    Transitions SHALL be explicit:
    CREATED -> ENRICHED -> ACTIVE -> UPDATED -> EXPIRED
    """
    CREATED = "created"
    ENRICHED = "enriched"
    ACTIVE = "active"
    UPDATED = "updated"
    EXPIRED = "expired"


class ResourceState(str, Enum):
    """
    Lifecycle states for a Resource Allocation — AURA-011 §8.

    Transitions SHALL be explicit:
    REQUESTED -> ALLOCATED -> MONITORING -> RELEASED

    An allocation that cannot be satisfied transitions to DEGRADED
    or EXHAUSTED instead of ALLOCATED.
    """
    REQUESTED = "requested"
    ALLOCATED = "allocated"
    MONITORING = "monitoring"
    DEGRADED = "degraded"
    EXHAUSTED = "exhausted"
    RELEASED = "released"


class StateTransitionError(Exception):
    """
    Raised when an invalid state transition is attempted.

    Example:
        Trying to transition from RUNNING -> QUEUED
    """
