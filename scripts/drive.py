"""Drive the real runtime through its public API and print every event.

python scripts/drive.py --list
python scripts/drive.py overlap
python scripts/drive.py all
"""
from __future__ import annotations

import asyncio
import logging
import sys
from collections import Counter
from collections.abc import Awaitable, Callable

from aura.execution.providers import EchoProvider
from aura.models.actions import Action
from aura.models.events import Event, EventType
from aura.models.task import Task, TaskResult
from aura.runtime.kernel import AURARuntime


class Trace:
    """Every event the runtime published, in order."""

    def __init__(self, runtime: AURARuntime) -> None:
        self.events: list[Event] = []
        for event_type in EventType:
            runtime.event_bus.subscribe(event_type, self._record)

    async def _record(self, event: Event) -> None:
        self.events.append(event)
        label = next((event.payload[k] for k in ("task_name", "name", "capability_id") if k in event.payload), "")
        print(f"  {event.event_type.value:<22} {str(event.correlation_id)[:8]}  {label}")

    def names(self, prefix: str) -> list[str]:
        return [e.event_type.value for e in self.events if e.event_type.value.startswith(prefix)]


def expect(actual: object, wanted: object, what: str) -> None:
    if actual != wanted:
        raise AssertionError(f"{what}: wanted {wanted}, got {actual}")


async def action(runtime: AURARuntime, trace: Trace) -> None:
    """An allowed action runs its full lifecycle once."""
    await runtime.register_capability(EchoProvider())
    result = await runtime.execute(Action(capability_id="core.echo", parameters={"message": "hi"}))
    expect(result.output, {"message": "hi"}, "output")
    expect(
        trace.names("Action"),
        ["ActionCreated", "ActionValidated", "ActionStarted", "ActionCompleted"],
        "lifecycle",
    )
    ids = {e.correlation_id for e in trace.events if e.event_type.value.startswith("Action")}
    expect(len(ids), 1, "distinct correlation ids")


async def denied(runtime: AURARuntime, trace: Trace) -> None:
    """A denied action never starts."""
    await runtime.register_capability(EchoProvider())
    runtime.governance.deny_capability("core.echo")
    result = await runtime.execute(Action(capability_id="core.echo", parameters={"message": "hi"}))
    print(f"  result: {result.status.value}, error: {result.error}")
    ran = {"ActionStarted", "ActionCompleted"} & set(trace.names("Action"))
    expect(ran, set(), "events that must not appear")
    expect(runtime.governance.audit_trail()[-1].allowed, False, "audited decision")


async def _run_diamond(runtime: AURARuntime, runs: int) -> list[str]:
    order: list[str] = []

    async def handler(task: Task) -> TaskResult:
        await asyncio.sleep(0.01)
        order.append(task.name)
        return TaskResult(output=task.name)

    runtime.scheduler.register_default_handler(handler)
    top = await runtime.scheduler.submit(Task(name="plan"))
    left = await runtime.scheduler.submit(Task(name="left", depends_on=[top.id]))
    right = await runtime.scheduler.submit(Task(name="right", depends_on=[top.id]))
    await runtime.scheduler.submit(Task(name="join", depends_on=[left.id, right.id]))
    await asyncio.gather(*(runtime.scheduler.run() for _ in range(runs)))
    return order


async def dag(runtime: AURARuntime, trace: Trace) -> None:
    """A diamond of tasks runs in dependency order."""
    order = await _run_diamond(runtime, runs=1)
    expect((order[0], sorted(order[1:3]), order[3:]), ("plan", ["left", "right"], ["join"]), "order")
    expect(Counter(trace.names("Task"))["TaskCompleted"], 4, "completed tasks")


async def overlap(runtime: AURARuntime, trace: Trace) -> None:
    """Three overlapping run() calls start each task once."""
    order = await _run_diamond(runtime, runs=3)
    expect(sorted(order), ["join", "left", "plan", "right"], "executions")
    expect(Counter(trace.names("Task"))["TaskStarted"], 4, "started tasks")


async def session(runtime: AURARuntime, trace: Trace) -> None:
    """Each session transition publishes one event, and sessions stay isolated."""
    mine = await runtime.sessions.create_session(user_id="nobi")
    other = await runtime.sessions.create_session(user_id="other")
    runtime.sessions.set_working_memory(mine.id, "secret", 42)
    expect(runtime.sessions.get_working_memory(other.id, "secret"), None, "other session's view")
    await runtime.sessions.suspend_session(mine.id)
    await runtime.sessions.resume_session(mine.id)
    await runtime.sessions.complete_session(mine.id)
    seen = Counter(trace.names("Session"))
    for name in ("SessionSuspended", "SessionResumed", "SessionCompleted"):
        expect(seen[name], 1, name)


Scenario = Callable[[AURARuntime, Trace], Awaitable[None]]
SCENARIOS: dict[str, Scenario] = {f.__name__: f for f in (action, denied, dag, overlap, session)}


# Confirmed defects that are not fixed yet, each with its task file. A listed scenario must fail.
# Once it passes, the gate fails until the entry is deleted, so a fix cannot go unnoticed.
KNOWN_DEFECTS = {"overlap": ".agents/tasks/fix-scheduler-overlap.md"}


async def drive(name: str) -> bool:
    print(f"\n{name}: {SCENARIOS[name].__doc__}")
    task_file = KNOWN_DEFECTS.get(name)
    try:
        async with AURARuntime() as runtime:
            await SCENARIOS[name](runtime, Trace(runtime))
    except Exception as exc:  # noqa: BLE001 - any error is a failed scenario
        print(f"  {'KNOWN DEFECT' if task_file else 'FAIL'}  {type(exc).__name__}: {exc}")
        if task_file:
            print(f"  See {task_file}")
        return bool(task_file)
    if task_file:
        print(f"  FAIL  fixed, but still listed. Remove {name!r} from KNOWN_DEFECTS.")
        return False
    print("  PASS")
    return True


async def main(argv: list[str]) -> int:
    if not argv or argv == ["--list"]:
        for name, scenario in SCENARIOS.items():
            print(f"{name:<10}{scenario.__doc__}")
        return 0
    names = list(SCENARIOS) if argv == ["all"] else argv
    if unknown := set(names) - set(SCENARIOS):
        print(f"Unknown scenario: {', '.join(sorted(unknown))}. Try --list.")
        return 2
    results = [await drive(name) for name in names]
    print(f"\n{sum(results)}/{len(results)} scenarios as expected")
    return 0 if all(results) else 1


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    sys.exit(asyncio.run(main(sys.argv[1:])))
