"""
Agent Scheduler — AURA-010

Coordinates the execution of specialized computational agents.

Work is modelled as a directed execution graph: each node is a task,
each edge is an explicit dependency. The scheduler coordinates
execution order, dependency resolution, parallelism, retries and
cancellation.

The scheduler performs orchestration only. It makes no domain-specific
decisions — those belong to the Reasoning and Planning Engines.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from ...models.events import Event, EventType
from ...models.state import TaskState
from ...models.task import FailureClass, Task, TaskResult
from ..event_bus.bus import EventBus

logger = logging.getLogger(__name__)

#: A callable that executes a task and returns its result.
TaskHandler = Callable[[Task], Awaitable[TaskResult]]

#: Task states from which a task never transitions again. A task in a
#: terminal state holds a recorded result that must not be overwritten.
_TERMINAL_STATES = frozenset(
    {
        TaskState.COMPLETED.value,
        TaskState.FAILED.value,
        TaskState.CANCELLED.value,
    }
)

#: Dependency states that can never reach COMPLETED, so a task depending
#: on them can never run.
_UNSATISFIABLE_DEPENDENCY_STATES = frozenset(
    {
        TaskState.FAILED.value,
        TaskState.CANCELLED.value,
    }
)


class AgentScheduler:
    """
    Schedules task execution (AURA-010).

    Execution order is resolved deterministically: a task becomes
    ready when every dependency has completed, and ready tasks are
    ordered by priority, then by insertion order. Parallel execution is
    bounded by `max_concurrency`.

    Args:
        event_bus: The bus used to publish task lifecycle events
        max_concurrency: Maximum number of tasks running at once
        default_timeout_ms: Default per-task timeout
    """

    def __init__(
        self,
        event_bus: EventBus,
        max_concurrency: int = 4,
        default_timeout_ms: int = 30000,
    ) -> None:
        self._event_bus = event_bus
        self._max_concurrency = max_concurrency
        self._default_timeout_ms = default_timeout_ms

        self._tasks: dict[UUID, Task] = {}
        self._order: list[UUID] = []
        self._handlers: dict[str, TaskHandler] = {}
        self._default_handler: TaskHandler | None = None
        self._running: set[UUID] = set()
        self._cancelled: set[UUID] = set()
        self._shutdown = False

        # Observability counters (AURA-010 §13).
        self._failure_count = 0
        self._retry_count = 0

    # --- Registration ---

    def register_handler(self, agent: str, handler: TaskHandler) -> None:
        """
        Register the handler that executes a given agent's tasks.

        Args:
            agent: The agent identifier
            handler: The async callable invoked with the task
        """
        self._handlers[agent] = handler

    def register_default_handler(self, handler: TaskHandler) -> None:
        """Register the handler used when no agent-specific handler exists."""
        self._default_handler = handler

    # --- Queueing ---

    async def submit(self, task: Task) -> Task:
        """
        Submit a task to the scheduler.

        The task is queued and its dependencies are validated. A task
        declaring an unknown dependency is rejected, because the
        scheduler SHALL NOT execute a task whose prerequisites cannot
        be satisfied. A dependency that has already failed or been
        cancelled is likewise rejected, because that prerequisite can
        never complete.

        Args:
            task: The task to queue

        Returns:
            The queued task

        Raises:
            ValueError: If a declared dependency is unknown
            ValueError: If a declared dependency can never complete
            RuntimeError: If the scheduler has been shut down
        """
        if self._shutdown:
            raise RuntimeError("Scheduler has been shut down")

        for dependency_id in task.depends_on:
            if dependency_id not in self._tasks:
                raise ValueError(
                    f"Unknown dependency {dependency_id} for task {task.id}"
                )
            dependency = self._tasks[dependency_id]
            if dependency.state in _UNSATISFIABLE_DEPENDENCY_STATES:
                raise ValueError(
                    f"Dependency {dependency_id} for task {task.id} is "
                    f"{dependency.state} and can never complete"
                )

        self._tasks[task.id] = task
        self._order.append(task.id)
        task.state = TaskState.QUEUED.value

        await self._publish(EventType.TASK_CREATED, task)
        await self._publish(EventType.TASK_QUEUED, task)

        logger.info(f"Task queued: {task.name} ({task.id})")
        return task

    # --- Execution ---

    async def run(self) -> dict[UUID, TaskResult]:
        """
        Run all queued tasks to completion.

        Tasks execute in dependency order. Independent tasks run in
        parallel, bounded by the concurrency limit. A task whose
        dependency failed or was cancelled is skipped.

        Tasks that already reached a terminal state are left untouched,
        so calling run() again does not re-execute completed work and
        does not overwrite a recorded result.

        Returns:
            A mapping of task id to its result
        """
        results: dict[UUID, TaskResult] = {}
        pending = [
            task_id
            for task_id in self._order
            if not self._is_terminal(task_id)
        ]

        while pending:
            ready = self._ready_tasks(pending)
            blocked = [task_id for task_id in pending if task_id not in ready]

            if not ready:
                # Everything left is blocked by an unsatisfiable dependency.
                for task_id in blocked:
                    task = self._tasks[task_id]
                    if self._is_terminal(task_id):
                        continue
                    task.state = TaskState.CANCELLED.value
                    task.result = TaskResult(
                        success=False,
                        error="Blocked by an unsatisfied dependency",
                    )
                    results[task_id] = task.result
                    await self._publish(EventType.TASK_CANCELLED, task)
                break

            batch = ready[: self._max_concurrency]
            remaining = ready[self._max_concurrency :]

            # Claim the dispatched tasks before awaiting them. The claim
            # is what makes dispatch atomic with respect to a concurrent
            # run(): without it, two overlapping run() calls could
            # select the same queued task and execute it twice.
            for task_id in batch:
                self._tasks[task_id].state = TaskState.SCHEDULED.value

            completed = await asyncio.gather(
                *(self._execute(task_id) for task_id in batch),
                return_exceptions=False,
            )
            for task_id, result in zip(batch, completed, strict=True):
                results[task_id] = result

            pending = remaining + blocked

        return results

    async def _execute(self, task_id: UUID) -> TaskResult:
        """Execute a single task, honouring retries and cancellation."""
        task = self._tasks[task_id]
        self._running.add(task_id)

        task.state = TaskState.SCHEDULED.value
        await self._publish(EventType.TASK_SCHEDULED, task)

        handler = self._handlers.get(task.agent, self._default_handler)

        if handler is None:
            task.state = TaskState.FAILED.value
            task.fail("No handler registered for agent")
            self._failure_count += 1
            self._running.discard(task_id)
            await self._publish(EventType.TASK_FAILED, task)
            return task.result  # type: ignore[return-value]

        max_attempts = task.max_retries + 1

        for attempt in range(max_attempts):
            if task_id in self._cancelled:
                task.state = TaskState.CANCELLED.value
                task.result = TaskResult(success=False, error="Cancelled")
                self._running.discard(task_id)
                await self._publish(EventType.TASK_CANCELLED, task)
                return task.result

            task.attempts = attempt + 1
            task.state = TaskState.RUNNING.value
            await self._publish(EventType.TASK_STARTED, task)

            start = time.perf_counter()
            try:
                result = await asyncio.wait_for(
                    handler(task),
                    timeout=task.timeout_ms / 1000,
                )
            except TimeoutError:
                result = TaskResult(
                    success=False,
                    error=f"Task timed out after {task.timeout_ms}ms",
                    metadata={"failure_class": FailureClass.TRANSIENT.value},
                )
            except Exception as exc:  # noqa: BLE001
                result = TaskResult(
                    success=False,
                    error=str(exc),
                    metadata={"failure_class": FailureClass.PERMANENT.value},
                )

            duration_ms = (time.perf_counter() - start) * 1000
            result.metadata.setdefault("duration_ms", round(duration_ms, 3))

            if result.success:
                task.result = result
                task.state = TaskState.COMPLETED.value
                self._running.discard(task_id)
                await self._publish(EventType.TASK_COMPLETED, task)
                return result

            failure_class = FailureClass(
                result.metadata.get("failure_class", FailureClass.PERMANENT.value)
            )

            if failure_class == FailureClass.PERMANENT:
                break

            if attempt < max_attempts - 1:
                self._retry_count += 1
                logger.info(
                    f"Retrying task {task.name} "
                    f"(attempt {task.attempts + 1}/{max_attempts})"
                )

        task.fail(result.error or "Task failed")
        task.state = TaskState.FAILED.value
        self._failure_count += 1
        self._running.discard(task_id)
        await self._publish(EventType.TASK_FAILED, task)
        return task.result  # type: ignore[return-value]

    # --- Cancellation ---

    async def cancel(self, task_id: UUID) -> bool:
        """
        Cancel a task.

        A queued task is cancelled immediately. A running task is
        marked for cancellation and completes as cancelled.

        Args:
            task_id: The task to cancel

        Returns:
            True when the task was cancelled
        """
        task = self._tasks.get(task_id)
        if task is None:
            return False

        self._cancelled.add(task_id)

        if task.state in (TaskState.CREATED.value, TaskState.QUEUED.value):
            task.state = TaskState.CANCELLED.value
            task.result = TaskResult(success=False, error="Cancelled")
            await self._publish(EventType.TASK_CANCELLED, task)
            return True

        return True

    async def shutdown(self) -> None:
        """
        Shut the scheduler down.

        Every task that has not reached a terminal state is cancelled,
        so no work is left in flight and no queued task can later be
        executed. The scheduler refuses new submissions afterwards.

        This is idempotent.
        """
        self._shutdown = True
        for task_id in list(self._order):
            task = self._tasks.get(task_id)
            if task is None or task.state in _TERMINAL_STATES:
                continue
            task.state = TaskState.CANCELLED.value
            task.result = TaskResult(success=False, error="Scheduler shut down")
            self._cancelled.add(task_id)
            await self._publish(EventType.TASK_CANCELLED, task)

    # --- Introspection ---

    def get(self, task_id: UUID) -> Task | None:
        """Return a tracked task by id."""
        return self._tasks.get(task_id)

    def state_of(self, task_id: UUID) -> TaskState | None:
        """Return the lifecycle state of a task."""
        task = self._tasks.get(task_id)
        if task is None:
            return None
        return TaskState(task.state)

    def ready_tasks(self) -> list[Task]:
        """Return queued tasks whose dependencies are all satisfied."""
        return [self._tasks[task_id] for task_id in self._ready_tasks(self._order)]

    def metrics(self) -> dict[str, Any]:
        """
        Return scheduler observability counters (AURA-010 §13).

        Returns:
            Queue length, active tasks, failure and retry counts
        """
        return {
            "queue_length": len(
                [t for t in self._tasks.values() if t.state == TaskState.QUEUED.value]
            ),
            "active_tasks": len(self._running),
            "total_tasks": len(self._tasks),
            "failure_count": self._failure_count,
            "retry_count": self._retry_count,
            "max_concurrency": self._max_concurrency,
        }

    # --- Internals ---

    def _is_terminal(self, task_id: UUID) -> bool:
        """
        Return True when a task has reached a terminal state.

        Terminal tasks hold a recorded result and must not be
        re-executed, re-cancelled or overwritten by a later run().
        """
        task = self._tasks.get(task_id)
        if task is None:
            return True
        return task.state in _TERMINAL_STATES

    def _ready_tasks(self, candidates: list[UUID]) -> list[UUID]:
        """
        Return candidate task ids whose dependencies are satisfied.

        Ready tasks are ordered by priority, then by insertion order.
        """
        ready: list[UUID] = []

        for task_id in candidates:
            task = self._tasks.get(task_id)
            if task is None or task.state != TaskState.QUEUED.value:
                continue

            if all(
                self._tasks.get(dep_id) is not None
                and self._tasks[dep_id].state == TaskState.COMPLETED.value
                for dep_id in task.depends_on
            ):
                ready.append(task_id)

        ready.sort(
            key=lambda task_id: (
                -int(self._tasks[task_id].priority),
                self._order.index(task_id),
            )
        )
        return ready

    async def _publish(self, event_type: EventType, task: Task) -> None:
        """Publish a task event with correlation_id propagation."""
        await self._event_bus.publish(
            Event(
                event_type=event_type,
                source="scheduler",
                payload={
                    "task_id": str(task.id),
                    "task_name": task.name,
                    "agent": task.agent,
                    "state": task.state,
                    "attempts": task.attempts,
                },
                correlation_id=task.correlation_id,
            )
        )
