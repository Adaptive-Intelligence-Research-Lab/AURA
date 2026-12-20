"""End-to-end test — the v0.2.0 Runtime Kernel flow.

Exercises the complete path defined by the v0.2.0 runtime flow:
create a session -> build context -> schedule a task -> execute a
capability through the extended governance gate.
"""
import pytest

from aura.execution.providers import EchoProvider
from aura.models.actions import Action
from aura.models.context import ContextNode, ContextNodeType
from aura.models.events import Event, EventType
from aura.models.state import SessionState, TaskState
from aura.models.task import Task, TaskResult
from aura.runtime.context.engine import InMemoryContextSource
from aura.runtime.kernel import AURARuntime


class TestRuntimeKernelFlow:
    """The representative end-to-end v0.2.0 flow."""

    @pytest.mark.asyncio
    async def test_full_kernel_flow(self):
        """Session -> context -> task -> capability executes end to end."""
        runtime = AURARuntime()
        await runtime.initialize()
        await runtime.start()
        await runtime.register_capability(EchoProvider())

        received: list[EventType] = []

        async def record(event: Event) -> None:
            received.append(event.event_type)

        for event_type in (
            EventType.SESSION_CREATED,
            EventType.CONTEXT_BUILT,
            EventType.TASK_SCHEDULED,
            EventType.ACTION_COMPLETED,
        ):
            runtime.event_bus.subscribe(event_type, record)

        # 1. Create a session and give it a goal.
        session = await runtime.sessions.create_session(user_id="alice")
        runtime.sessions.add_goal(session.id, "deliver the release", priority=10)

        assert runtime.sessions.state_of(session.id) == SessionState.ACTIVE

        # 2. Build context from a registered source.
        runtime.context_engine.register_source(
            InMemoryContextSource(
                [
                    ContextNode(
                        content={"text": "release checklist"},
                        node_type=ContextNodeType.PROJECT,
                    )
                ]
            )
        )

        goal = runtime.sessions.get(session.id).active_goals()[0]
        context = await runtime.context_engine.build_context(
            goal.description, session_id=session.id
        )
        assert len(context.graph.nodes) == 1

        # 3. Schedule a task through the scheduler.
        async def handler(task: Task) -> TaskResult:
            return TaskResult(success=True, output={"prepared": True})

        runtime.scheduler.register_default_handler(handler)

        task = await runtime.scheduler.submit(Task(name="prepare-release"))
        await runtime.scheduler.run()

        assert runtime.scheduler.state_of(task.id) == TaskState.COMPLETED

        # 4. Execute a capability through the extended governance gate.
        action = Action(capability_id="core.echo", parameters={"message": "released"})
        result = await runtime.execute(action)

        assert result.success is True
        assert result.output == {"message": "released"}

        # The expected event sequence was published.
        assert EventType.SESSION_CREATED in received
        assert EventType.CONTEXT_BUILT in received
        assert EventType.TASK_SCHEDULED in received
        assert EventType.ACTION_COMPLETED in received

        await runtime.stop()

    @pytest.mark.asyncio
    async def test_governance_denial_still_publishes_failure(self):
        """A denied capability publishes ACTION_FAILED in the v0.2.0 flow."""
        runtime = AURARuntime()
        await runtime.initialize()
        await runtime.start()
        await runtime.register_capability(EchoProvider())

        received: list[EventType] = []

        async def record(event: Event) -> None:
            received.append(event.event_type)

        runtime.event_bus.subscribe(EventType.ACTION_FAILED, record)

        runtime.governance.deny_capability("core.echo")

        result = await runtime.execute(
            Action(capability_id="core.echo", parameters={"message": "denied"})
        )

        assert result.success is False
        assert EventType.ACTION_FAILED in received

        await runtime.stop()

    @pytest.mark.asyncio
    async def test_session_recovery_preserves_state(self):
        """A suspended session recovers with its goal intact."""
        runtime = AURARuntime()
        await runtime.initialize()
        await runtime.start()

        session = await runtime.sessions.create_session()
        runtime.sessions.add_goal(session.id, "keep me")

        await runtime.sessions.suspend_session(session.id)
        await runtime.sessions.recover_session(session.id)

        recovered = runtime.sessions.get(session.id)
        assert recovered.state == SessionState.ACTIVE.value
        assert len(recovered.goals) == 1

        await runtime.stop()

    @pytest.mark.asyncio
    async def test_runtime_stops_cleanly_with_all_subsystems(self):
        """The runtime stops cleanly with every subsystem wired."""
        runtime = AURARuntime()
        await runtime.initialize()
        await runtime.start()

        await runtime.stop()

        health = await runtime.health()
        assert health["started"] is False
