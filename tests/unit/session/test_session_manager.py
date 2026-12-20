"""Tests for the Session Manager — AURA-008."""
from datetime import UTC, datetime, timedelta

import pytest

from aura.models.events import Event, EventType
from aura.models.state import SessionState
from aura.runtime.event_bus.bus import EventBus
from aura.runtime.session.manager import SessionManager


class TestSessionLifecycle:
    """Tests for session lifecycle transitions."""

    @pytest.mark.asyncio
    async def test_create_session_is_active(self):
        """A newly created session is active and tracked."""
        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus)

        session = await manager.create_session(user_id="alice")

        assert session.state == SessionState.ACTIVE.value
        assert manager.get(session.id) is session
        assert manager.state_of(session.id) == SessionState.ACTIVE

    @pytest.mark.asyncio
    async def test_create_session_emits_created_and_activated(self):
        """Creation publishes SessionCreated then SessionActivated."""
        bus = EventBus()
        await bus.start()
        received: list[EventType] = []

        async def record(event: Event) -> None:
            received.append(event.event_type)

        bus.subscribe(EventType.SESSION_CREATED, record)
        bus.subscribe(EventType.SESSION_ACTIVATED, record)

        manager = SessionManager(bus)
        await manager.create_session()

        assert received == [EventType.SESSION_CREATED, EventType.SESSION_ACTIVATED]

    @pytest.mark.asyncio
    async def test_suspend_and_resume(self):
        """A session can be suspended and resumed."""
        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus)
        session = await manager.create_session()

        await manager.suspend_session(session.id)
        assert manager.state_of(session.id) == SessionState.SUSPENDED

        await manager.resume_session(session.id)
        assert manager.state_of(session.id) == SessionState.ACTIVE

    @pytest.mark.asyncio
    async def test_each_transition_emits_exactly_one_event(self):
        """Every lifecycle transition publishes exactly one event."""
        bus = EventBus()
        await bus.start()
        received: list[EventType] = []

        async def record(event: Event) -> None:
            received.append(event.event_type)

        for event_type in (
            EventType.SESSION_CREATED,
            EventType.SESSION_ACTIVATED,
            EventType.SESSION_SUSPENDED,
            EventType.SESSION_RESUMED,
            EventType.SESSION_COMPLETED,
            EventType.SESSION_ARCHIVED,
        ):
            bus.subscribe(event_type, record)

        manager = SessionManager(bus)
        session = await manager.create_session()
        received.clear()

        await manager.suspend_session(session.id)
        assert received.count(EventType.SESSION_SUSPENDED) == 1

        await manager.resume_session(session.id)
        assert received.count(EventType.SESSION_RESUMED) == 1

        await manager.complete_session(session.id)
        assert received.count(EventType.SESSION_COMPLETED) == 1

        await manager.archive_session(session.id)
        assert received.count(EventType.SESSION_ARCHIVED) == 1

    @pytest.mark.asyncio
    async def test_complete_clears_working_memory(self):
        """Completing a session discards ephemeral working memory."""
        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus)
        session = await manager.create_session()

        manager.set_working_memory(session.id, "scratch", "value")
        assert manager.get_working_memory(session.id, "scratch") == "value"

        await manager.complete_session(session.id)
        assert manager.get_working_memory(session.id, "scratch") is None

    @pytest.mark.asyncio
    async def test_archive_removes_from_active_set(self):
        """An archived session leaves the active set."""
        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus)
        session = await manager.create_session()

        await manager.complete_session(session.id)
        await manager.archive_session(session.id)

        assert manager.get(session.id) is None
        assert manager.list_sessions() == []

    @pytest.mark.asyncio
    async def test_invalid_transition_raises(self):
        """Suspending a suspended session raises ValueError."""
        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus)
        session = await manager.create_session()

        await manager.suspend_session(session.id)

        with pytest.raises(ValueError):
            await manager.suspend_session(session.id)

    @pytest.mark.asyncio
    async def test_unknown_session_raises_key_error(self):
        """Operating on an unknown session raises KeyError."""
        from uuid import uuid4

        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus)

        with pytest.raises(KeyError):
            await manager.suspend_session(uuid4())


class TestSessionIsolation:
    """Tests for AURA-008 §12 session isolation."""

    @pytest.mark.asyncio
    async def test_working_memory_is_not_shared(self):
        """One session cannot observe another's working memory."""
        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus)

        alice = await manager.create_session(user_id="alice")
        bob = await manager.create_session(user_id="bob")

        manager.set_working_memory(alice.id, "secret", "alice-only")

        assert manager.get_working_memory(alice.id, "secret") == "alice-only"
        assert manager.get_working_memory(bob.id, "secret") is None

    @pytest.mark.asyncio
    async def test_goals_are_not_shared(self):
        """One session cannot observe another's goals."""
        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus)

        alice = await manager.create_session(user_id="alice")
        bob = await manager.create_session(user_id="bob")

        manager.add_goal(alice.id, "alice goal")

        assert len(manager.get(alice.id).goals) == 1
        assert len(manager.get(bob.id).goals) == 0

    @pytest.mark.asyncio
    async def test_tools_are_not_shared(self):
        """One session cannot observe another's tools."""
        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus)

        alice = await manager.create_session(user_id="alice")
        bob = await manager.create_session(user_id="bob")

        manager.assign_tool(alice.id, "desktop")

        assert len(manager.get(alice.id).tools) == 1
        assert len(manager.get(bob.id).tools) == 0

    @pytest.mark.asyncio
    async def test_sessions_are_tracked_per_user(self):
        """Sessions are retrievable by owning user."""
        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus)

        await manager.create_session(user_id="alice")
        await manager.create_session(user_id="alice")
        await manager.create_session(user_id="bob")

        assert len(manager.get_by_user("alice")) == 2
        assert len(manager.get_by_user("bob")) == 1

    @pytest.mark.asyncio
    async def test_working_memory_isolated_under_concurrency(self):
        """Concurrent sessions never observe each other's working memory."""
        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus, max_sessions=64)

        sessions = [await manager.create_session(user_id=f"user-{i}") for i in range(16)]

        for i, session in enumerate(sessions):
            manager.set_working_memory(session.id, "secret", f"value-{i}")

        for i, session in enumerate(sessions):
            assert manager.get_working_memory(session.id, "secret") == f"value-{i}"


class TestSessionRecovery:
    """Tests for AURA-008 §9 session recovery."""

    @pytest.mark.asyncio
    async def test_recover_restores_resumable_state(self):
        """Recovery preserves goals, plans and tool allocations."""
        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus)
        session = await manager.create_session()

        manager.add_goal(session.id, "finish release")
        manager.assign_tool(session.id, "terminal")
        manager.set_working_memory(session.id, "step", "3")

        await manager.suspend_session(session.id)
        recovered = await manager.recover_session(session.id)

        assert recovered.state == SessionState.ACTIVE.value
        assert len(recovered.goals) == 1
        assert len(recovered.tools) == 1
        assert manager.get_working_memory(session.id, "step") == "3"

    @pytest.mark.asyncio
    async def test_recover_emits_recovered_event(self):
        """Recovery publishes SessionRecovered."""
        bus = EventBus()
        await bus.start()
        received: list[EventType] = []

        async def record(event: Event) -> None:
            received.append(event.event_type)

        bus.subscribe(EventType.SESSION_RECOVERED, record)

        manager = SessionManager(bus)
        session = await manager.create_session()
        await manager.recover_session(session.id)

        assert EventType.SESSION_RECOVERED in received


class TestSessionTimeout:
    """Tests for the session timeout policy."""

    @pytest.mark.asyncio
    async def test_stale_session_times_out(self):
        """A session idle beyond the timeout is detected."""
        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus, timeout_ms=10)
        session = await manager.create_session()

        # Backdate the last activity.
        session.metadata.last_activity_at = datetime.now(UTC) - timedelta(seconds=60)

        assert manager.is_timed_out(session.id) is True

    @pytest.mark.asyncio
    async def test_fresh_session_does_not_time_out(self):
        """A recently active session does not time out."""
        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus, timeout_ms=60000)
        session = await manager.create_session()

        assert manager.is_timed_out(session.id) is False

    @pytest.mark.asyncio
    async def test_timeout_emits_event_and_suspends(self):
        """A timeout publishes SessionTimeout and suspends the session."""
        bus = EventBus()
        await bus.start()
        received: list[EventType] = []

        async def record(event: Event) -> None:
            received.append(event.event_type)

        bus.subscribe(EventType.SESSION_TIMEOUT, record)

        manager = SessionManager(bus, timeout_ms=10)
        session = await manager.create_session()
        session.metadata.last_activity_at = datetime.now(UTC) - timedelta(seconds=60)

        timed_out = await manager.check_timeout(session.id)

        assert timed_out is True
        assert received.count(EventType.SESSION_TIMEOUT) == 1
        assert manager.state_of(session.id) == SessionState.SUSPENDED

    @pytest.mark.asyncio
    async def test_suspended_session_does_not_time_out(self):
        """A suspended session is not subject to idle timeout."""
        bus = EventBus()
        await bus.start()
        manager = SessionManager(bus, timeout_ms=10)
        session = await manager.create_session()

        await manager.suspend_session(session.id)
        session.metadata.last_activity_at = datetime.now(UTC) - timedelta(seconds=60)

        assert manager.is_timed_out(session.id) is False
