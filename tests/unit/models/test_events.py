"""Tests for Event model — AURA-SPEC-003."""
from datetime import UTC, datetime
from uuid import UUID

import pytest

from aura.models.events import Event, EventType


class TestEventType:
    def test_action_lifecycle_events(self):
        assert EventType.ACTION_CREATED == "ActionCreated"
        assert EventType.ACTION_VALIDATED == "ActionValidated"
        assert EventType.ACTION_STARTED == "ActionStarted"
        assert EventType.ACTION_COMPLETED == "ActionCompleted"
        assert EventType.ACTION_FAILED == "ActionFailed"

    def test_capability_events(self):
        assert EventType.CAPABILITY_REGISTERED == "CapabilityRegistered"
        assert EventType.CAPABILITY_UNREGISTERED == "CapabilityUnregistered"

    def test_runtime_events(self):
        assert EventType.RUNTIME_STARTED == "RuntimeStarted"
        assert EventType.RUNTIME_STOPPED == "RuntimeStopped"

    def test_v01_event_types_are_preserved(self):
        """The v0.1 vocabulary remains a subset of the v0.2.0 enum."""
        v01_types = {
            EventType.ACTION_CREATED,
            EventType.ACTION_VALIDATED,
            EventType.ACTION_STARTED,
            EventType.ACTION_COMPLETED,
            EventType.ACTION_FAILED,
            EventType.CAPABILITY_REGISTERED,
            EventType.CAPABILITY_UNREGISTERED,
            EventType.RUNTIME_STARTED,
            EventType.RUNTIME_STOPPED,
        }
        assert v01_types <= set(EventType)

    def test_v02_event_groups_present(self):
        """v0.2.0 adds session, context, task, resource and governance events."""
        for event_type in (
            EventType.SESSION_CREATED,
            EventType.SESSION_ACTIVATED,
            EventType.SESSION_SUSPENDED,
            EventType.SESSION_RESUMED,
            EventType.SESSION_COMPLETED,
            EventType.SESSION_ARCHIVED,
            EventType.SESSION_RECOVERED,
            EventType.SESSION_TIMEOUT,
            EventType.CONTEXT_BUILT,
            EventType.CONTEXT_UPDATED,
            EventType.CONTEXT_EXPIRED,
            EventType.TASK_CREATED,
            EventType.TASK_QUEUED,
            EventType.TASK_SCHEDULED,
            EventType.TASK_STARTED,
            EventType.TASK_COMPLETED,
            EventType.TASK_FAILED,
            EventType.TASK_CANCELLED,
            EventType.RESOURCE_ALLOCATED,
            EventType.RESOURCE_RELEASED,
            EventType.RESOURCE_EXHAUSTED,
            EventType.POLICY_EVALUATED,
            EventType.GOVERNANCE_DENIED,
        ):
            assert event_type in set(EventType)

    def test_all_event_types_are_unique_strings(self):
        """Every event type carries a distinct PascalCase string value."""
        values = [event_type.value for event_type in EventType]
        assert len(values) == len(set(values))
        for value in values:
            assert value[0].isupper()
            assert " " not in value


class TestEvent:
    def test_event_is_frozen(self):
        event = Event(
            event_type=EventType.ACTION_CREATED,
            source="test",
        )
        with pytest.raises(AttributeError):
            event.source = "other"  # type: ignore[misc]

    def test_event_has_unique_id(self):
        e1 = Event(event_type=EventType.ACTION_CREATED, source="test")
        e2 = Event(event_type=EventType.ACTION_CREATED, source="test")
        assert e1.event_id != e2.event_id

    def test_event_has_timestamp(self):
        before = datetime.now(UTC)
        event = Event(event_type=EventType.ACTION_CREATED, source="test")
        after = datetime.now(UTC)
        assert before <= event.timestamp <= after
        assert event.timestamp.tzinfo is UTC

    def test_event_has_correlation_id(self):
        event = Event(event_type=EventType.ACTION_CREATED, source="test")
        assert isinstance(event.correlation_id, UUID)

    def test_event_schema_version(self):
        event = Event(event_type=EventType.ACTION_CREATED, source="test")
        assert event.schema_version == "1.0.0"

    def test_event_with_payload(self):
        event = Event(
            event_type=EventType.ACTION_CREATED,
            source="test",
            payload={"action_id": "123"},
        )
        assert event.payload == {"action_id": "123"}

    def test_to_dict(self):
        event = Event(
            event_type=EventType.ACTION_COMPLETED,
            source="executor",
            payload={"output": {"message": "hi"}},
        )
        d = event.to_dict()
        assert d["event_type"] == "ActionCompleted"
        assert d["source"] == "executor"
        assert d["schema_version"] == "1.0.0"
        assert "event_id" in d
        assert "timestamp" in d
        assert "correlation_id" in d

    def test_to_dict_payload(self):
        event = Event(
            event_type=EventType.ACTION_CREATED,
            source="test",
            payload={"key": "value"},
        )
        d = event.to_dict()
        assert d["payload"] == {"key": "value"}
