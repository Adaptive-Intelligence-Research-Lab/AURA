"""Tests for the Agent Scheduler — AURA-010."""
import asyncio

import pytest

from aura.models.events import Event, EventType
from aura.models.state import TaskState
from aura.models.task import FailureClass, Task, TaskPriority, TaskResult
from aura.runtime.event_bus.bus import EventBus
from aura.runtime.scheduler.scheduler import AgentScheduler


async def ok_handler(task: Task) -> TaskResult:
    """A handler that always succeeds."""
    return TaskResult(success=True, output={"task": task.name})


class TestTaskQueueing:
    """Tests for task submission."""

    @pytest.mark.asyncio
    async def test_submit_queues_task(self):
        """A submitted task enters the queued state."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus)

        task = await scheduler.submit(Task(name="work"))

        assert task.state == TaskState.QUEUED.value
        assert scheduler.state_of(task.id) == TaskState.QUEUED

    @pytest.mark.asyncio
    async def test_submit_emits_created_and_queued(self):
        """Submission publishes TaskCreated then TaskQueued."""
        bus = EventBus()
        await bus.start()
        received: list[EventType] = []

        async def record(event: Event) -> None:
            received.append(event.event_type)

        bus.subscribe(EventType.TASK_CREATED, record)
        bus.subscribe(EventType.TASK_QUEUED, record)

        scheduler = AgentScheduler(bus)
        await scheduler.submit(Task(name="work"))

        assert received == [EventType.TASK_CREATED, EventType.TASK_QUEUED]

    @pytest.mark.asyncio
    async def test_submit_with_unknown_dependency_raises(self):
        """A task with an unsatisfiable dependency is rejected."""
        from uuid import uuid4

        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus)

        task = Task(name="orphan", depends_on=[uuid4()])

        with pytest.raises(ValueError):
            await scheduler.submit(task)


class TestDependencyResolution:
    """Tests for AURA-010 §10 dependency management."""

    @pytest.mark.asyncio
    async def test_dependency_runs_first(self):
        """A dependency executes before the task that requires it."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus)
        scheduler.register_default_handler(ok_handler)

        order: list[str] = []

        async def tracking_handler(task: Task) -> TaskResult:
            order.append(task.name)
            return TaskResult(success=True)

        scheduler.register_default_handler(tracking_handler)

        first = await scheduler.submit(Task(name="first"))
        second = await scheduler.submit(Task(name="second", depends_on=[first.id]))

        await scheduler.run()

        assert order == ["first", "second"]
        assert scheduler.state_of(second.id) == TaskState.COMPLETED

    @pytest.mark.asyncio
    async def test_independent_tasks_run_in_parallel(self):
        """Independent tasks execute concurrently."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus, max_concurrency=4)

        running = 0
        peak = 0

        async def concurrent_handler(task: Task) -> TaskResult:
            nonlocal running, peak
            running += 1
            peak = max(peak, running)
            await asyncio.sleep(0.01)
            running -= 1
            return TaskResult(success=True)

        scheduler.register_default_handler(concurrent_handler)

        for i in range(4):
            await scheduler.submit(Task(name=f"task-{i}"))

        await scheduler.run()

        assert peak > 1

    @pytest.mark.asyncio
    async def test_concurrency_is_bounded(self):
        """Parallel execution respects the concurrency limit."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus, max_concurrency=2)

        running = 0
        peak = 0

        async def concurrent_handler(task: Task) -> TaskResult:
            nonlocal running, peak
            running += 1
            peak = max(peak, running)
            await asyncio.sleep(0.01)
            running -= 1
            return TaskResult(success=True)

        scheduler.register_default_handler(concurrent_handler)

        for i in range(6):
            await scheduler.submit(Task(name=f"task-{i}"))

        await scheduler.run()

        assert peak <= 2

    @pytest.mark.asyncio
    async def test_blocked_task_is_cancelled(self):
        """A task whose dependency failed is cancelled, not executed."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus)

        async def failing_handler(task: Task) -> TaskResult:
            return TaskResult(
                success=False,
                error="boom",
                metadata={"failure_class": FailureClass.PERMANENT.value},
            )

        scheduler.register_default_handler(failing_handler)

        first = await scheduler.submit(Task(name="first"))
        second = await scheduler.submit(Task(name="second", depends_on=[first.id]))

        await scheduler.run()

        assert scheduler.state_of(first.id) == TaskState.FAILED
        assert scheduler.state_of(second.id) == TaskState.CANCELLED


class TestPriorityOrdering:
    """Tests for AURA-010 §8 priority-based scheduling."""

    @pytest.mark.asyncio
    async def test_higher_priority_runs_first(self):
        """Among ready tasks, higher priority executes first."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus)

        order: list[str] = []

        async def tracking_handler(task: Task) -> TaskResult:
            order.append(task.name)
            return TaskResult(success=True)

        scheduler.register_default_handler(tracking_handler)

        await scheduler.submit(Task(name="low", priority=TaskPriority.LOW))
        await scheduler.submit(Task(name="critical", priority=TaskPriority.CRITICAL))
        await scheduler.submit(Task(name="normal", priority=TaskPriority.NORMAL))

        await scheduler.run()

        assert order == ["critical", "normal", "low"]


class TestRetryAndFailure:
    """Tests for AURA-010 §11 failure handling."""

    @pytest.mark.asyncio
    async def test_transient_failure_is_retried(self):
        """A transient failure is retried and can succeed."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus)

        attempts = 0

        async def flaky_handler(task: Task) -> TaskResult:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                return TaskResult(
                    success=False,
                    error="temporary",
                    metadata={"failure_class": FailureClass.TRANSIENT.value},
                )
            return TaskResult(success=True)

        scheduler.register_default_handler(flaky_handler)

        task = await scheduler.submit(Task(name="flaky", max_retries=1))
        await scheduler.run()

        assert attempts == 2
        assert scheduler.state_of(task.id) == TaskState.COMPLETED
        assert scheduler.metrics()["retry_count"] == 1

    @pytest.mark.asyncio
    async def test_permanent_failure_is_not_retried(self):
        """A permanent failure is not retried."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus)

        attempts = 0

        async def failing_handler(task: Task) -> TaskResult:
            nonlocal attempts
            attempts += 1
            return TaskResult(
                success=False,
                error="permanent",
                metadata={"failure_class": FailureClass.PERMANENT.value},
            )

        scheduler.register_default_handler(failing_handler)

        task = await scheduler.submit(Task(name="doomed", max_retries=3))
        await scheduler.run()

        assert attempts == 1
        assert scheduler.state_of(task.id) == TaskState.FAILED
        assert scheduler.metrics()["failure_count"] == 1

    @pytest.mark.asyncio
    async def test_missing_handler_fails_task(self):
        """A task with no registered handler fails."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus)

        task = await scheduler.submit(Task(name="orphan"))
        await scheduler.run()

        assert scheduler.state_of(task.id) == TaskState.FAILED


class TestCancellation:
    """Tests for task cancellation."""

    @pytest.mark.asyncio
    async def test_cancel_queued_task(self):
        """Cancelling a queued task marks it cancelled."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus)

        task = await scheduler.submit(Task(name="work"))
        cancelled = await scheduler.cancel(task.id)

        assert cancelled is True
        assert scheduler.state_of(task.id) == TaskState.CANCELLED

    @pytest.mark.asyncio
    async def test_cancel_emits_event(self):
        """Cancelling a task publishes TaskCancelled."""
        bus = EventBus()
        await bus.start()
        received: list[EventType] = []

        async def record(event: Event) -> None:
            received.append(event.event_type)

        bus.subscribe(EventType.TASK_CANCELLED, record)

        scheduler = AgentScheduler(bus)
        task = await scheduler.submit(Task(name="work"))
        await scheduler.cancel(task.id)

        assert received.count(EventType.TASK_CANCELLED) == 1

    @pytest.mark.asyncio
    async def test_cancel_unknown_task_returns_false(self):
        """Cancelling an unknown task reports failure."""
        from uuid import uuid4

        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus)

        assert await scheduler.cancel(uuid4()) is False


class TestSchedulerObservability:
    """Tests for AURA-010 §13 observability."""

    @pytest.mark.asyncio
    async def test_metrics_expose_counters(self):
        """Metrics expose queue, active, failure and retry counts."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus)
        scheduler.register_default_handler(ok_handler)

        await scheduler.submit(Task(name="work"))
        metrics = scheduler.metrics()

        assert metrics["queue_length"] == 1
        assert metrics["active_tasks"] == 0
        assert metrics["total_tasks"] == 1
        assert metrics["failure_count"] == 0
        assert metrics["retry_count"] == 0

        await scheduler.run()

        assert scheduler.metrics()["queue_length"] == 0

    @pytest.mark.asyncio
    async def test_ready_tasks_reports_satisfied_dependencies(self):
        """ready_tasks lists only tasks whose dependencies are met."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus)

        first = await scheduler.submit(Task(name="first"))
        await scheduler.submit(Task(name="second", depends_on=[first.id]))

        ready = scheduler.ready_tasks()
        assert [t.name for t in ready] == ["first"]


class TestSchedulerConcurrency:
    """Tests for concurrent task submission and dependency cycles."""

    @pytest.mark.asyncio
    async def test_concurrent_submissions_all_complete(self):
        """Tasks submitted concurrently all run to completion."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus, max_concurrency=8)

        async def handler(task: Task) -> TaskResult:
            await asyncio.sleep(0)
            return TaskResult(success=True, output=task.name)

        scheduler.register_default_handler(handler)

        await asyncio.gather(*(scheduler.submit(Task(name=f"t-{i}")) for i in range(50)))
        results = await scheduler.run()

        assert len([r for r in results.values() if r.success]) == 50

    @pytest.mark.asyncio
    async def test_dependency_cycle_terminates(self):
        """A dependency cycle must not hang the scheduler."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus)

        a = await scheduler.submit(Task(name="a"))
        b = Task(name="b", depends_on=[a.id])
        a.depends_on = [b.id]

        # The run must terminate rather than deadlock.
        await asyncio.wait_for(scheduler.run(), timeout=2.0)

    @pytest.mark.asyncio
    async def test_failed_dependency_does_not_block_sibling(self):
        """A dependent is cancelled while an unrelated sibling still runs."""
        bus = EventBus()
        await bus.start()
        scheduler = AgentScheduler(bus)

        async def handler(task: Task) -> TaskResult:
            if task.name == "bad":
                return TaskResult(
                    success=False,
                    error="boom",
                    metadata={"failure_class": FailureClass.PERMANENT.value},
                )
            return TaskResult(success=True)

        scheduler.register_default_handler(handler)

        bad = await scheduler.submit(Task(name="bad"))
        dependent = await scheduler.submit(Task(name="dependent", depends_on=[bad.id]))
        sibling = await scheduler.submit(Task(name="sibling"))

        await scheduler.run()

        assert scheduler.state_of(bad.id) == TaskState.FAILED
        assert scheduler.state_of(dependent.id) == TaskState.CANCELLED
        assert scheduler.state_of(sibling.id) == TaskState.COMPLETED
