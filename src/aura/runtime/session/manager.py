"""
Session Manager — AURA-008

Coordinates the runtime's cognitive workspace for each user interaction.

The Session Manager creates, suspends, resumes, completes and archives
sessions. It tracks active goals, ephemeral working memory, allocated
tools and per-session resources.

Isolation (AURA-008 §12):
    Session state SHALL NOT be observable across unrelated sessions.
    Every accessor is scoped to a single session id.

Lifecycle signalling is event-driven: each transition publishes exactly
one event on the injected EventBus with correlation_id propagation.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from ...models.events import Event, EventType
from ...models.session import Goal, Session, SessionMetadata
from ...models.state import SessionState
from ..event_bus.bus import EventBus

logger = logging.getLogger(__name__)


class SessionManager:
    """
    Manages runtime sessions (AURA-008).

    The manager owns session state. It does not perform reasoning,
    planning, or long-term memory storage.

    Args:
        event_bus: The bus used to publish session lifecycle events
        timeout_ms: Idle timeout after which a session is considered stale
        max_sessions: Maximum number of concurrently active sessions
    """

    def __init__(
        self,
        event_bus: EventBus,
        timeout_ms: int = 300000,
        max_sessions: int = 16,
    ) -> None:
        self._event_bus = event_bus
        self._timeout_ms = timeout_ms
        self._max_sessions = max_sessions

        self._sessions: dict[UUID, Session] = {}
        self._archived: dict[UUID, Session] = {}

    # --- Accessors ---

    def get(self, session_id: UUID) -> Session | None:
        """Return an active session by id, or None if not tracked."""
        return self._sessions.get(session_id)

    def get_by_user(self, user_id: str) -> list[Session]:
        """Return all active sessions belonging to a user."""
        return [s for s in self._sessions.values() if s.user_id == user_id]

    def list_sessions(self) -> list[Session]:
        """Return all active sessions."""
        return list(self._sessions.values())

    def state_of(self, session_id: UUID) -> SessionState | None:
        """Return the lifecycle state of a session."""
        session = self._sessions.get(session_id)
        if session is None:
            return None
        return SessionState(session.state)

    def is_timed_out(self, session_id: UUID) -> bool:
        """
        Return True when a session has exceeded its idle timeout.

        Only ACTIVE sessions are subject to timeout. A suspended
        session retains its state indefinitely.
        """
        session = self._sessions.get(session_id)
        if session is None or session.state != SessionState.ACTIVE.value:
            return False

        elapsed_ms = (
            datetime.now(UTC) - session.metadata.last_activity_at
        ).total_seconds() * 1000
        return elapsed_ms > self._timeout_ms

    # --- Lifecycle ---

    async def create_session(
        self,
        user_id: str = "default",
        device_ids: list[str] | None = None,
        correlation_id: UUID | None = None,
    ) -> Session:
        """
        Create and activate a new session.

        Args:
            user_id: The owning user
            device_ids: Devices associated with the session
            correlation_id: Correlation id for event propagation

        Returns:
            The newly created session in the ACTIVE state

        Raises:
            RuntimeError: If the maximum session count is exceeded
        """
        if len(self._sessions) >= self._max_sessions:
            raise RuntimeError(
                f"Maximum session count reached: {self._max_sessions}"
            )

        metadata = SessionMetadata(
            user_id=user_id,
            runtime_version="0.2.0",
            device_ids=list(device_ids or []),
        )
        session = Session(user_id=user_id, metadata=metadata)

        if correlation_id is not None:
            session.correlation_id = correlation_id

        session.state = SessionState.ACTIVE.value
        self._sessions[session.id] = session

        await self._publish(
            EventType.SESSION_CREATED,
            session,
            {"user_id": user_id},
        )
        await self._publish(EventType.SESSION_ACTIVATED, session)

        logger.info(f"Session created: {session.id}")
        return session

    async def suspend_session(self, session_id: UUID) -> Session:
        """
        Suspend a session, preserving its recoverable state.

        Working memory is retained so the session can be resumed,
        matching AURA-008 §9.

        Args:
            session_id: The session to suspend

        Returns:
            The suspended session

        Raises:
            KeyError: If the session is not tracked
            ValueError: If the session is not active
        """
        session = self._require_active(session_id, SessionState.ACTIVE)
        session.state = SessionState.SUSPENDED.value
        session.touch()

        await self._publish(EventType.SESSION_SUSPENDED, session)
        logger.info(f"Session suspended: {session_id}")
        return session

    async def resume_session(self, session_id: UUID) -> Session:
        """
        Resume a suspended session.

        Args:
            session_id: The session to resume

        Returns:
            The resumed session

        Raises:
            KeyError: If the session is not tracked
            ValueError: If the session is not suspended
        """
        session = self._require_active(session_id, SessionState.SUSPENDED)
        session.state = SessionState.ACTIVE.value
        session.touch()

        await self._publish(EventType.SESSION_RESUMED, session)
        logger.info(f"Session resumed: {session_id}")
        return session

    async def complete_session(self, session_id: UUID) -> Session:
        """
        Complete a session and discard its ephemeral working memory.

        Args:
            session_id: The session to complete

        Returns:
            The completed session
        """
        session = self._require_active(session_id, SessionState.ACTIVE)
        session.state = SessionState.COMPLETED.value
        session.working_memory.clear()

        await self._publish(EventType.SESSION_COMPLETED, session)
        logger.info(f"Session completed: {session_id}")
        return session

    async def archive_session(self, session_id: UUID) -> Session:
        """
        Archive a completed session, releasing it from the active set.

        Args:
            session_id: The session to archive

        Returns:
            The archived session
        """
        session = self._require_active(session_id, SessionState.COMPLETED)
        session.state = SessionState.ARCHIVED.value
        session.working_memory.clear()

        self._sessions.pop(session_id, None)
        self._archived[session_id] = session

        await self._publish(EventType.SESSION_ARCHIVED, session)
        logger.info(f"Session archived: {session_id}")
        return session

    async def recover_session(self, session_id: UUID) -> Session:
        """
        Recover an interrupted session, restoring its resumable state.

        Recovery preserves active goals, plans, tool allocations and
        context references, and avoids repeating completed work
        (AURA-008 §9).

        Args:
            session_id: The session to recover

        Returns:
            The recovered session in the ACTIVE state
        """
        session = self._sessions.get(session_id)
        if session is None:
            session = self._archived.get(session_id)
        if session is None:
            raise KeyError(f"Unknown session: {session_id}")

        session.state = SessionState.RECOVERING.value
        session.touch()

        await self._publish(
            EventType.SESSION_RECOVERED,
            session,
            {
                "goals": len(session.goals),
                "plans": len(session.plans),
                "tools": len(session.tools),
            },
        )

        session.state = SessionState.ACTIVE.value
        self._sessions[session_id] = session

        await self._publish(EventType.SESSION_RESUMED, session)
        logger.info(f"Session recovered: {session_id}")
        return session

    async def check_timeout(self, session_id: UUID) -> bool:
        """
        Check a session for idle timeout and publish SessionTimeout.

        Args:
            session_id: The session to check

        Returns:
            True when the session timed out
        """
        if not self.is_timed_out(session_id):
            return False

        session = self._sessions[session_id]
        session.state = SessionState.SUSPENDED.value

        await self._publish(EventType.SESSION_TIMEOUT, session)
        logger.info(f"Session timed out: {session_id}")
        return True

    # --- Session content ---

    def add_goal(self, session_id: UUID, description: str, priority: int = 0) -> Goal:
        """
        Add a goal to a session.

        Args:
            session_id: The owning session
            description: The goal description
            priority: Relative priority of the goal

        Returns:
            The created goal
        """
        session = self._require(session_id)
        goal = session.add_goal(Goal(description=description, priority=priority))
        return goal

    def set_working_memory(self, session_id: UUID, key: str, value: Any) -> None:
        """Store a value in a session's ephemeral working memory."""
        session = self._require(session_id)
        session.working_memory.set(key, value)
        session.touch()

    def get_working_memory(self, session_id: UUID, key: str, default: Any = None) -> Any:
        """
        Read a value from a session's working memory.

        Scoped to a single session — another session's working memory
        is never reachable through this accessor.
        """
        session = self._require(session_id)
        return session.working_memory.get(key, default)

    def assign_tool(self, session_id: UUID, tool_id: str, kind: str = "execution") -> None:
        """Allocate a tool to a session."""
        from ...models.session import ActiveTool

        session = self._require(session_id)
        session.tools.append(ActiveTool(tool_id=tool_id, kind=kind))
        session.touch()

    def record_resource(self, session_id: UUID, name: str, allocation: Any) -> None:
        """Record a resource allocation against a session."""
        session = self._require(session_id)
        session.resource_allocations[name] = allocation
        session.touch()

    # --- Internals ---

    def _require(self, session_id: UUID) -> Session:
        session = self._sessions.get(session_id)
        if session is None:
            raise KeyError(f"Unknown session: {session_id}")
        return session

    def _require_active(self, session_id: UUID, expected: SessionState) -> Session:
        session = self._require(session_id)
        if session.state != expected.value:
            raise ValueError(
                f"Session {session_id} is {session.state}, expected {expected.value}"
            )
        return session

    async def _publish(
        self,
        event_type: EventType,
        session: Session,
        extra_payload: dict | None = None,
    ) -> None:
        """Publish a session event with correlation_id propagation."""
        payload: dict[str, Any] = {
            "session_id": str(session.id),
            "user_id": session.user_id,
        }
        if extra_payload:
            payload.update(extra_payload)

        await self._event_bus.publish(
            Event(
                event_type=event_type,
                source="session_manager",
                payload=payload,
                correlation_id=session.correlation_id,
            )
        )
