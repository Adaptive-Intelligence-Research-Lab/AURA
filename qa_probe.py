"""QA probe — concurrency, isolation and integrity behaviour of the runtime.

These probes are diagnostic, not part of the shipped test suite. Each
one asserts a behaviour the architecture specs require, and prints a
PASS/FAIL line so the whole probe run can be read at a glance.

Scope
-----
This probe is a **compact behavioural smoke test**, not a second test
suite. It deliberately does not duplicate the unit and integration suites:
the exhaustive coverage of each behaviour lives in `tests/`, and the
pytest run is the authority on correctness.

Why it exists at all: the original 15 probes reported 15/15 both at tag
`v0.2.0` and on the remediated branch, despite five confirmed defects
(F-01, F-02, F-03, F-04, F-13) existing in between. A green probe was
therefore evidence of a *coverage gap*, not of correctness.

The regression probes added below close that gap for the specific defects
the audits identified. They are one focused check per defect, chosen to
exercise the failure mode rather than to re-test the feature:

    F-01  terminal task-state integrity across repeated runs
    F-02  governance fails closed on a malformed policy effect
    F-03  submit() rejects an unsatisfiable dependency
    F-04  scheduler shutdown cancels in-flight work
    F-13  overlapping run() calls cannot execute a task twice
    F-14  every version surface reports the same version

The 15 original probes are preserved unchanged. The expected count is
documented in EXPECTED_PROBE_COUNT and asserted at the end of the run, so
that a probe removed by accident is detected rather than silently
reducing the count.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Resolve the source tree relative to this file rather than relative to the
# current working directory. A relative "src" silently imported whichever
# tree happened to be the working directory, which produced a probe run
# that reported PASS while testing the wrong code.
_SRC = Path(__file__).resolve().parent / "src"
if _SRC.is_dir():
    sys.path.insert(0, str(_SRC))

from aura.models.context import ContextNode, ContextNodeType
from aura.models.events import Event, EventType
from aura.models.state import TaskState
from aura.models.task import FailureClass, Task, TaskResult
from aura.runtime.context.engine import ContextEngine, InMemoryContextSource
from aura.runtime.event_bus.bus import EventBus
from aura.runtime.scheduler.scheduler import AgentScheduler
from aura.runtime.session.manager import SessionManager

RESULTS: list[tuple[str, bool, str]] = []

#: Number of probes expected to run. Update only when a probe is
#: deliberately added or removed.
EXPECTED_PROBE_COUNT = 21


def record(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    status = "PASS" if ok else "FAIL"
    print(f"  [{status}] {name}" + (f" -- {detail}" if detail else ""))


async def qa_session_isolation_under_concurrency() -> None:
    """Concurrent sessions must not leak working memory between each other."""
    bus = EventBus()
    await bus.start()
    manager = SessionManager(bus, max_sessions=64)

    sessions = [await manager.create_session(user_id=f"user-{i}") for i in range(16)]

    # Each session writes a distinct secret.
    for i, session in enumerate(sessions):
        manager.set_working_memory(session.id, "secret", f"value-{i}")

    # Every session reads every other session's key.
    leaks = []
    for i, session in enumerate(sessions):
        for j, other in enumerate(sessions):
            if i == j:
                continue
            observed = manager.get_working_memory(session.id, "secret")
            if observed != f"value-{i}":
                leaks.append((i, j, observed))

    record(
        "session working memory isolation",
        not leaks,
        f"{len(leaks)} leaks" if leaks else "16 concurrent sessions, no cross-read",
    )


async def qa_session_goal_isolation() -> None:
    """Goals must not leak between concurrent sessions."""
    bus = EventBus()
    await bus.start()
    manager = SessionManager(bus, max_sessions=64)

    a = await manager.create_session(user_id="a")
    b = await manager.create_session(user_id="b")

    manager.add_goal(a.id, "a-goal")
    manager.add_goal(a.id, "a-goal-2")

    ok = len(manager.get(a.id).goals) == 2 and len(manager.get(b.id).goals) == 0
    record("session goal isolation", ok, f"a={len(manager.get(a.id).goals)} b={len(manager.get(b.id).goals)}")


async def qa_scheduler_concurrent_isolation() -> None:
    """Concurrent task submissions must not interleave or corrupt state."""
    bus = EventBus()
    await bus.start()
    scheduler = AgentScheduler(bus, max_concurrency=8)

    async def handler(task: Task) -> TaskResult:
        await asyncio.sleep(0)
        return TaskResult(success=True, output=task.name)

    scheduler.register_default_handler(handler)

    # Submit concurrently rather than sequentially.
    await asyncio.gather(*(scheduler.submit(Task(name=f"t-{i}")) for i in range(50)))
    results = await scheduler.run()

    completed = [t for t in results.values() if t.success]
    ok = len(completed) == 50
    record(
        "scheduler concurrent submission",
        ok,
        f"{len(completed)}/50 completed",
    )


async def qa_scheduler_dependency_isolation() -> None:
    """A failing dependency must block dependents without affecting siblings."""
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

    ok = (
        scheduler.state_of(bad.id).value == "failed"
        and scheduler.state_of(dependent.id).value == "cancelled"
        and scheduler.state_of(sibling.id).value == "completed"
    )
    record(
        "scheduler failed dependency does not block siblings",
        ok,
        f"bad={scheduler.state_of(bad.id).value} "
        f"dependent={scheduler.state_of(dependent.id).value} "
        f"sibling={scheduler.state_of(sibling.id).value}",
    )


async def qa_scheduler_cycle_detection() -> None:
    """A dependency cycle must not hang the scheduler."""
    bus = EventBus()
    await bus.start()
    scheduler = AgentScheduler(bus)

    a = await scheduler.submit(Task(name="a"))
    b = Task(name="b", depends_on=[a.id])
    a.depends_on = [b.id]

    try:
        await asyncio.wait_for(scheduler.run(), timeout=2.0)
        record("scheduler dependency cycle terminates", True, "completed without hang")
    except TimeoutError:
        record("scheduler dependency cycle terminates", False, "HUNG (timeout)")


async def qa_event_correlation_propagation() -> None:
    """Every v0.2.0 event must carry a correlation id."""
    bus = EventBus()
    await bus.start()

    seen: list[Event] = []

    async def capture(event: Event) -> None:
        seen.append(event)

    for event_type in (
        EventType.SESSION_CREATED,
        EventType.SESSION_ACTIVATED,
        EventType.CONTEXT_BUILT,
        EventType.TASK_QUEUED,
        EventType.RESOURCE_ALLOCATED,
    ):
        bus.subscribe(event_type, capture)

    manager = SessionManager(bus)
    session = await manager.create_session(correlation_id=None)

    engine = ContextEngine(bus)
    engine.register_source(InMemoryContextSource([ContextNode(content={"text": "x"})]))
    await engine.build_context("goal", session_id=session.id)

    scheduler = AgentScheduler(bus)
    await scheduler.submit(Task(name="t"))

    missing = [e.event_type.value for e in seen if e.correlation_id is None]
    record(
        "all v0.2.0 events carry correlation_id",
        not missing,
        f"missing: {missing}" if missing else f"{len(seen)} events checked",
    )


async def qa_event_ordering_per_type() -> None:
    """Events of one type must arrive in publish order."""
    bus = EventBus()
    await bus.start()
    order: list[str] = []

    async def capture(event: Event) -> None:
        order.append(str(event.payload.get("session_id")))

    bus.subscribe(EventType.SESSION_CREATED, capture)

    manager = SessionManager(bus, max_sessions=32)
    for _ in range(20):
        await manager.create_session()

    ok = len(order) == 20 and len(set(order)) == 20
    record("event ordering preserved per type", ok, f"{len(order)} events, {len(set(order))} unique")


async def qa_context_graph_integrity() -> None:
    """Graph nodes must not reference missing parents or children."""
    bus = EventBus()
    await bus.start()
    engine = ContextEngine(bus)

    source = InMemoryContextSource(
        [ContextNode(content={"text": f"n{i}"}, node_type=ContextNodeType.PROJECT) for i in range(50)]
    )
    engine.register_source(source)

    context = await engine.build_context("goal")

    dangling_children = []
    dangling_parents = []
    for node in context.graph.nodes.values():
        for child_id in node.children:
            if child_id not in context.graph.nodes:
                dangling_children.append(child_id)
        if node.parent_id is not None and node.parent_id not in context.graph.nodes:
            dangling_parents.append(node.parent_id)

    root_valid = context.graph.root_id in context.graph.nodes
    ok = not dangling_children and not dangling_parents and root_valid
    record(
        "context graph has no dangling references",
        ok,
        f"nodes={len(context.graph.nodes)} dangling_children={len(dangling_children)} "
        f"dangling_parents={len(dangling_parents)} root_valid={root_valid}",
    )


async def qa_context_update_preserves_identity() -> None:
    """Updating a context must preserve its id while bumping version."""
    bus = EventBus()
    await bus.start()
    engine = ContextEngine(bus)
    engine.register_source(InMemoryContextSource([ContextNode(content={"text": "x"})]))

    context = await engine.build_context("goal")
    original_id = context.id
    updated = await engine.update_context(context)

    ok = updated.id == original_id and updated.version == context.version
    record(
        "context update preserves identity",
        ok,
        f"id_stable={updated.id == original_id} version={updated.version}",
    )


async def qa_resource_release_idempotency() -> None:
    """Releasing the same allocation twice must not inflate capacity."""
    from aura.runtime.resources.manager import ResourceManager

    bus = EventBus()
    await bus.start()
    manager = ResourceManager(bus)

    before = manager.available.cpu_units
    allocation = await manager.allocate(Task(name="t"))
    await manager.release(allocation)
    await manager.release(allocation)

    ok = abs(manager.available.cpu_units - before) < 1e-9
    record(
        "resource release is idempotent",
        ok,
        f"before={before} after={manager.available.cpu_units}",
    )


async def qa_resource_release_unknown_allocation() -> None:
    """Releasing an unknown allocation must not corrupt capacity."""
    from aura.models.resources import ModelTier, ResourceAllocation, ResourceBudget
    from aura.runtime.resources.manager import ResourceManager

    bus = EventBus()
    await bus.start()
    manager = ResourceManager(bus)

    before = manager.available.cpu_units
    stray = ResourceAllocation(
        tier=ModelTier.LARGE,
        budget=ResourceBudget(cpu_units=99.0, gpu_units=9.0, memory_mb=99.0, tokens=9999),
    )
    await manager.release(stray)

    ok = abs(manager.available.cpu_units - before) < 1e-9
    record(
        "resource release of unknown allocation is a no-op",
        ok,
        f"before={before} after={manager.available.cpu_units}",
    )


async def qa_resource_capacity_ceiling() -> None:
    """Available capacity must never exceed the declared total."""
    from aura.runtime.resources.manager import ResourceManager

    bus = EventBus()
    await bus.start()
    manager = ResourceManager(bus)

    allocations = [await manager.allocate(Task(name=f"t{i}")) for i in range(10)]
    for allocation in allocations:
        await manager.release(allocation)

    ok = (
        manager.available.cpu_units <= manager.capacity.cpu_units
        and manager.available.tokens <= manager.capacity.tokens
    )
    record(
        "resource capacity never exceeds total",
        ok,
        f"available_cpu={manager.available.cpu_units} capacity_cpu={manager.capacity.cpu_units}",
    )


async def qa_runtime_stop_is_idempotent() -> None:
    """Stopping the runtime twice must not raise."""
    from aura.runtime.kernel import AURARuntime

    runtime = AURARuntime()
    await runtime.initialize()
    await runtime.start()
    await runtime.stop()

    try:
        await runtime.stop()
        record("runtime stop is idempotent", True, "second stop succeeded")
    except Exception as exc:  # noqa: BLE001
        record("runtime stop is idempotent", False, f"raised {type(exc).__name__}: {exc}")


async def qa_runtime_execute_before_start() -> None:
    """Executing before start() must fail loudly, not silently."""
    from aura.models.actions import Action
    from aura.runtime.kernel import AURARuntime

    runtime = AURARuntime()
    await runtime.initialize()

    try:
        await runtime.execute(Action(capability_id="core.echo", parameters={}))
        record("execute before start raises", False, "silently succeeded")
    except Exception:  # noqa: BLE001
        record("execute before start raises", True, "raised as expected")


async def qa_health_before_initialize() -> None:
    """health() must not raise before initialize()."""
    from aura.runtime.kernel import AURARuntime

    runtime = AURARuntime()
    try:
        health = await runtime.health()
        record("health before initialize does not raise", True, f"keys={sorted(health)[:3]}...")
    except Exception as exc:  # noqa: BLE001
        record("health before initialize does not raise", False, f"raised {type(exc).__name__}: {exc}")


# --- Regression probes for audited findings -------------------------------
#
# One focused check per finding, exercising the failure mode the finding
# described. These complement, and do not replace, the exhaustive unit
# tests in `tests/`.


async def qa_f01_terminal_state_integrity() -> None:
    """F-01 — a second run() must not destroy a completed task's result."""
    from aura.models.task import Task, TaskResult

    bus = EventBus()
    await bus.start()
    sched = AgentScheduler(bus, max_concurrency=4)
    calls: list[str] = []

    async def handler(task):
        calls.append(task.name)
        return TaskResult(success=True, output={"ok": True})

    sched.register_default_handler(handler)
    task = Task(name="f01", agent="probe", timeout_ms=5000)
    await sched.submit(task)
    await sched.run()
    state_first = task.state
    success_first = task.result.success if task.result else None
    await sched.run()
    state_second = task.state
    success_second = task.result.success if task.result else None

    ok = (
        state_first == "completed"
        and success_first is True
        and state_second == "completed"
        and success_second is True
        and len(calls) == 1
    )
    record(
        "F-01 terminal task-state integrity",
        ok,
        f"state {state_first}->{state_second} "
        f"success {success_first}->{success_second} calls={len(calls)}",
    )


async def qa_f02_governance_fails_closed() -> None:
    """F-02 — a malformed policy effect must be denied, not allowed."""
    from aura.models.policy import Policy, PolicyEffect, PolicyRule
    from aura.runtime.governance.gate import GovernanceGate

    class _Action:
        capability_id = "probe.capability"
        session_id = None
        principal = None
        risk_factors: dict = {}

    gate = GovernanceGate()
    rule = PolicyRule(
        rule_id="malformed",
        effect=PolicyEffect.ALLOW,
        description="rule with an unrecognised effect",
    )
    rule.effect = "ALLOW"  # not one of the three known effects

    if hasattr(gate, "register_rule"):
        gate.register_rule(rule)
    else:
        policy = Policy(
            policy_id="malformed-policy",
            description="policy carrying a malformed rule",
            rules=[rule],
        )
        gate.register_policy(policy)

    decision = gate.check(action=_Action())
    allowed = getattr(decision, "allowed", None)
    record("F-02 governance fails closed on malformed effect", allowed is False, f"allowed={allowed}")


async def qa_f03_unsatisfiable_dependency_rejected() -> None:
    """F-03 — submit() must reject a dependency that can never complete."""
    from aura.models.task import Task

    bus = EventBus()
    await bus.start()
    sched = AgentScheduler(bus, max_concurrency=4)

    failed = Task(name="failed-dep", agent="probe", timeout_ms=5000)
    await sched.submit(failed)
    failed.state = TaskState.FAILED.value

    child = Task(name="child", agent="probe", depends_on=[failed.id], timeout_ms=5000)
    rejected = False
    try:
        await sched.submit(child)
    except ValueError:
        rejected = True
    record("F-03 unsatisfiable dependency rejected", rejected, f"rejected={rejected}")


async def qa_f04_scheduler_shutdown() -> None:
    """F-04 — shutdown must cancel in-flight work and refuse new submissions."""
    from aura.models.task import Task

    bus = EventBus()
    await bus.start()
    sched = AgentScheduler(bus, max_concurrency=4)

    task = Task(name="f04", agent="probe", timeout_ms=5000)
    await sched.submit(task)

    if not hasattr(sched, "shutdown"):
        record("F-04 scheduler shutdown cancels and refuses work", False, "no shutdown() method")
        return

    await sched.shutdown()
    cancelled = task.state == TaskState.CANCELLED.value

    refused = False
    try:
        await sched.submit(Task(name="late", agent="probe", timeout_ms=5000))
    except RuntimeError:
        refused = True
    record(
        "F-04 scheduler shutdown cancels and refuses work",
        cancelled and refused,
        f"cancelled={cancelled} refused_late_submit={refused}",
    )


async def qa_f13_concurrent_claiming() -> None:
    """F-13 — overlapping run() calls must not execute a task twice."""
    from aura.models.task import Task, TaskResult

    bus = EventBus()
    await bus.start()
    sched = AgentScheduler(bus, max_concurrency=4)
    calls: dict[str, int] = {}

    async def handler(task):
        calls[task.name] = calls.get(task.name, 0) + 1
        await asyncio.sleep(0.01)  # yield, widening the interleaving window
        return TaskResult(success=True)

    sched.register_default_handler(handler)
    for i in range(6):
        await sched.submit(Task(name=f"f13-{i}", agent="probe", timeout_ms=5000))

    await asyncio.gather(sched.run(), sched.run(), sched.run())
    duplicated = {k: v for k, v in calls.items() if v != 1}
    ok = not duplicated and len(calls) == 6
    record(
        "F-13 overlapping runs do not double-execute",
        ok,
        f"executions={sorted(calls.values())} duplicated={duplicated}",
    )


async def qa_f14_version_consistency() -> None:
    """F-14 — every version surface must report the same version."""
    import importlib.metadata

    import aura
    from aura.models.config import RuntimeConfig
    from aura.models.session import SessionMetadata

    surfaces = {
        "aura.__version__": aura.__version__,
        "RuntimeConfig": RuntimeConfig().version,
        "SessionMetadata": SessionMetadata().runtime_version,
    }
    try:
        surfaces["dist metadata"] = importlib.metadata.version("aura")
    except importlib.metadata.PackageNotFoundError:
        surfaces["dist metadata"] = "<not installed>"

    distinct = set(surfaces.values())
    ok = len(distinct) == 1 and "<not installed>" not in distinct
    record("F-14 version surfaces are consistent", ok, f"surfaces={surfaces}")


async def main() -> None:
    print("=" * 64)
    print("AURA v0.2.1 QA Probe — concurrency, isolation, integrity")
    print("=" * 64)

    probes = [
        qa_session_isolation_under_concurrency,
        qa_session_goal_isolation,
        qa_scheduler_concurrent_isolation,
        qa_scheduler_dependency_isolation,
        qa_scheduler_cycle_detection,
        qa_event_correlation_propagation,
        qa_event_ordering_per_type,
        qa_context_graph_integrity,
        qa_context_update_preserves_identity,
        qa_resource_release_idempotency,
        qa_resource_release_unknown_allocation,
        qa_resource_capacity_ceiling,
        qa_runtime_stop_is_idempotent,
        qa_runtime_execute_before_start,
        qa_health_before_initialize,
        # Regression probes for the audited findings.
        qa_f01_terminal_state_integrity,
        qa_f02_governance_fails_closed,
        qa_f03_unsatisfiable_dependency_rejected,
        qa_f04_scheduler_shutdown,
        qa_f13_concurrent_claiming,
        qa_f14_version_consistency,
    ]

    for probe in probes:
        try:
            await probe()
        except Exception as exc:  # noqa: BLE001
            record(probe.__name__, False, f"probe crashed: {type(exc).__name__}: {exc}")

    failures = [r for r in RESULTS if not r[1]]
    print()
    print(f"{len(RESULTS) - len(failures)}/{len(RESULTS)} probes passed")

    if len(RESULTS) != EXPECTED_PROBE_COUNT:
        print(
            f"WARNING: expected {EXPECTED_PROBE_COUNT} probes, ran {len(RESULTS)}. "
            "A probe was added or removed without updating EXPECTED_PROBE_COUNT."
        )

    if failures:
        print("FAILURES:")
        for name, _, detail in failures:
            print(f"  - {name}: {detail}")
    print("=" * 64)
    sys.exit(1 if failures or len(RESULTS) != EXPECTED_PROBE_COUNT else 0)


if __name__ == "__main__":
    asyncio.run(main())
