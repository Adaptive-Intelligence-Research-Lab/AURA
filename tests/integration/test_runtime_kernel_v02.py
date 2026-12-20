"""Integration tests for the v0.2.0 Runtime Kernel."""
import pytest

from aura.models.actions import Action
from aura.models.config import AuraConfig, ResourceConfig, SchedulerConfig, SessionConfig
from aura.models.context import ContextNode, ContextNodeType
from aura.models.events import EventType
from aura.models.policy import Policy, PolicyEffect, PolicyRule
from aura.models.state import SessionState, TaskState
from aura.models.task import Task, TaskResult
from aura.runtime.context.engine import InMemoryContextSource
from aura.runtime.kernel import AURARuntime


class TestKernelWiring:
    """Tests for the v0.2.0 kernel composition."""

    @pytest.mark.asyncio
    async def test_subsystems_are_available_after_initialize(self):
        """Every v0.2.0 subsystem is exposed once initialized."""
        runtime = AURARuntime()
        await runtime.initialize()

        assert runtime.sessions is not None
        assert runtime.context_engine is not None
        assert runtime.resources is not None
        assert runtime.scheduler is not None

    @pytest.mark.asyncio
    async def test_existing_subsystems_remain_available(self):
        """The v0.1 subsystems are still exposed."""
        runtime = AURARuntime()
        await runtime.initialize()

        assert runtime.event_bus is not None
        assert runtime.state_manager is not None
        assert runtime.governance is not None
        assert runtime.registry is not None
        assert runtime.executor is not None

    @pytest.mark.asyncio
    async def test_subsystem_accessors_require_initialization(self):
        """Subsystem accessors assert when the runtime is not initialized."""
        runtime = AURARuntime()

        with pytest.raises(AssertionError):
            _ = runtime.sessions

    @pytest.mark.asyncio
    async def test_health_keeps_v01_keys_and_adds_new_sections(self):
        """health() preserves the v0.1 keys and adds the new sections."""
        runtime = AURARuntime()
        await runtime.initialize()
        await runtime.start()

        health = await runtime.health()

        for key in (
            "status",
            "initialized",
            "started",
            "runtime_id",
            "kernel_state",
            "capabilities",
        ):
            assert key in health

        assert "sessions" in health
        assert "scheduler" in health
        assert "resources" in health

        await runtime.stop()

    @pytest.mark.asyncio
    async def test_config_is_applied_to_subsystems(self):
        """Injected configuration reaches the subsystems."""
        config = AuraConfig(
            session=SessionConfig(timeout_ms=1234, max_sessions=3),
            scheduler=SchedulerConfig(max_concurrency=7),
            resources=ResourceConfig(cpu_units=1.5),
        )
        runtime = AURARuntime(config=config)
        await runtime.initialize()

        assert runtime.scheduler.metrics()["max_concurrency"] == 7
        assert runtime.resources.capacity.cpu_units == 1.5

        await runtime.stop()


class TestSubsystemInteraction:
    """Tests for cross-component coordination."""

    @pytest.mark.asyncio
    async def test_session_and_context_work_together(self):
        """A session's goal can seed the context engine."""
        runtime = AURARuntime()
        await runtime.initialize()
        await runtime.start()

        session = await runtime.sessions.create_session(user_id="alice")
        runtime.sessions.add_goal(session.id, "ship the release", priority=10)

        source = InMemoryContextSource(
            [
                ContextNode(
                    content={"text": "release notes"},
                    node_type=ContextNodeType.PROJECT,
                )
            ]
        )
        runtime.context_engine.register_source(source)

        goal = runtime.sessions.get(session.id).active_goals()[0]
        context = await runtime.context_engine.build_context(
            goal.description, session_id=session.id
        )

        assert context.goal == "ship the release"
        assert len(context.graph.nodes) == 1

        await runtime.stop()

    @pytest.mark.asyncio
    async def test_task_scheduling_through_kernel(self):
        """Tasks can be queued and run through the kernel scheduler."""
        runtime = AURARuntime()
        await runtime.initialize()
        await runtime.start()

        async def handler(task: Task) -> TaskResult:
            return TaskResult(success=True, output={"ran": task.name})

        runtime.scheduler.register_default_handler(handler)

        task = await runtime.scheduler.submit(Task(name="kernel-task"))
        results = await runtime.scheduler.run()

        assert results[task.id].success is True
        assert runtime.scheduler.state_of(task.id) == TaskState.COMPLETED

        await runtime.stop()

    @pytest.mark.asyncio
    async def test_resource_allocation_through_kernel(self):
        """Resources can be allocated and released through the kernel."""
        runtime = AURARuntime()
        await runtime.initialize()
        await runtime.start()

        before = runtime.resources.available.cpu_units
        allocation = await runtime.resources.allocate(Task(name="heavy"))
        await runtime.resources.release(allocation)

        assert runtime.resources.available.cpu_units == before

        await runtime.stop()

    @pytest.mark.asyncio
    async def test_audit_trail_records_kernel_execution(self):
        """Executing a capability through the kernel is audited."""
        from aura.execution.providers import EchoProvider

        runtime = AURARuntime()
        await runtime.initialize()
        await runtime.start()
        await runtime.register_capability(EchoProvider())

        await runtime.execute(Action(capability_id="core.echo", parameters={"message": "hi"}))

        trail = runtime.governance.audit_trail()
        assert len(trail) >= 1
        assert trail[-1].capability_id == "core.echo"
        assert trail[-1].allowed is True

        await runtime.stop()

    @pytest.mark.asyncio
    async def test_policy_denial_blocks_capability(self):
        """A registered deny policy prevents capability execution."""
        from aura.execution.providers import EchoProvider

        runtime = AURARuntime()
        await runtime.initialize()
        await runtime.start()
        await runtime.register_capability(EchoProvider())

        runtime.governance.register_policy(
            Policy(
                policy_id="block-echo",
                rules=[
                    PolicyRule(
                        rule_id="r1",
                        effect=PolicyEffect.DENY,
                        capabilities=["core.echo"],
                    )
                ],
            )
        )

        result = await runtime.execute(
            Action(capability_id="core.echo", parameters={"message": "blocked"})
        )

        assert result.success is False
        assert "governance" in (result.error or "").lower()

        await runtime.stop()

    @pytest.mark.asyncio
    async def test_session_events_reach_the_event_bus(self):
        """Session lifecycle events are published on the shared bus."""
        runtime = AURARuntime()
        await runtime.initialize()
        await runtime.start()

        received: list[EventType] = []

        async def record(event) -> None:
            received.append(event.event_type)

        runtime.event_bus.subscribe(EventType.SESSION_CREATED, record)

        session = await runtime.sessions.create_session()
        await runtime.sessions.suspend_session(session.id)

        assert EventType.SESSION_CREATED in received
        assert runtime.sessions.state_of(session.id) == SessionState.SUSPENDED

        await runtime.stop()
