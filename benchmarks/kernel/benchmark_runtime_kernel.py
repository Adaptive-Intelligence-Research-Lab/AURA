"""Runtime Kernel Performance Benchmark — AURA v0.2.0.

Measures every performance budget declared in the architecture
specifications (AURA-008 §13, AURA-009 §12, AURA-010 §12,
AURA-011 §14).

Budgets measured:
    Session    create < 100 ms, suspend < 50 ms, restore < 200 ms
    Context    build < 250 ms, update < 50 ms, retrieval < 100 ms, graph < 150 ms
    Scheduler  scheduling < 10 ms, queue insertion < 2 ms,
               dependency resolution < 5 ms, cancellation < 20 ms
    Resources  allocation < 5 ms, model selection < 10 ms,
               context budget < 10 ms, release < 5 ms
"""
from __future__ import annotations

import asyncio
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from aura.models.context import ContextNode, ContextNodeType
from aura.models.task import Task, TaskResult
from aura.runtime.context.engine import ContextEngine, InMemoryContextSource
from aura.runtime.event_bus.bus import EventBus
from aura.runtime.resources.manager import ResourceManager
from aura.runtime.scheduler.scheduler import AgentScheduler
from aura.runtime.session.manager import SessionManager

#: Number of iterations used for each measurement.
ITERATIONS = 200


def summarize(latencies_ms: list[float]) -> dict:
    """Return p50/p95/p99/min/max for a list of millisecond samples."""
    ordered = sorted(latencies_ms)
    return {
        "count": len(ordered),
        "p50": round(statistics.median(ordered), 4),
        "p95": round(ordered[int(len(ordered) * 0.95)], 4),
        "p99": round(ordered[int(len(ordered) * 0.99)], 4),
        "min": round(min(ordered), 4),
        "max": round(max(ordered), 4),
    }


def check(name: str, measured_p50: float, budget_ms: float) -> bool:
    """Report whether a measurement is within its budget."""
    ok = measured_p50 <= budget_ms
    status = "PASS" if ok else "FAIL"
    print(f"  [{status}] {name}: p50={measured_p50:.4f}ms (budget < {budget_ms}ms)")
    return ok


# --- Session benchmarks (AURA-008 §13) ---


async def bench_session_create(count: int) -> dict:
    """Measure session creation latency."""
    bus = EventBus()
    await bus.start()
    manager = SessionManager(bus, max_sessions=count + 16)

    latencies = []
    for _ in range(count):
        start = time.perf_counter()
        await manager.create_session(user_id="bench")
        latencies.append((time.perf_counter() - start) * 1000)

    return summarize(latencies)


async def bench_session_suspend(count: int) -> dict:
    """Measure session suspension latency."""
    bus = EventBus()
    await bus.start()
    manager = SessionManager(bus, max_sessions=count + 16)

    latencies = []
    for _ in range(count):
        session = await manager.create_session()
        start = time.perf_counter()
        await manager.suspend_session(session.id)
        latencies.append((time.perf_counter() - start) * 1000)

    return summarize(latencies)


async def bench_session_restore(count: int) -> dict:
    """Measure session restoration (recovery) latency."""
    bus = EventBus()
    await bus.start()
    manager = SessionManager(bus, max_sessions=count + 16)

    latencies = []
    for _ in range(count):
        session = await manager.create_session()
        manager.add_goal(session.id, "restore me")
        await manager.suspend_session(session.id)

        start = time.perf_counter()
        await manager.recover_session(session.id)
        latencies.append((time.perf_counter() - start) * 1000)

    return summarize(latencies)


# --- Context benchmarks (AURA-009 §12) ---


def build_source(count: int) -> InMemoryContextSource:
    """Build a context source with `count` candidate nodes."""
    return InMemoryContextSource(
        [
            ContextNode(
                content={"text": f"node-{i}"},
                node_type=ContextNodeType.PROJECT,
            )
            for i in range(count)
        ]
    )


async def bench_context_build(count: int) -> dict:
    """Measure initial context construction latency."""
    bus = EventBus()
    await bus.start()
    engine = ContextEngine(bus)
    engine.register_source(build_source(20))

    latencies = []
    for _ in range(count):
        start = time.perf_counter()
        await engine.build_context("benchmark goal")
        latencies.append((time.perf_counter() - start) * 1000)

    return summarize(latencies)


async def bench_context_update(count: int) -> dict:
    """Measure context update latency."""
    bus = EventBus()
    await bus.start()
    engine = ContextEngine(bus)
    engine.register_source(build_source(20))

    latencies = []
    for _ in range(count):
        context = await engine.build_context("benchmark goal")
        start = time.perf_counter()
        await engine.update_context(context)
        latencies.append((time.perf_counter() - start) * 1000)

    return summarize(latencies)


async def bench_context_retrieval(count: int) -> dict:
    """Measure context retrieval latency."""
    bus = EventBus()
    await bus.start()
    engine = ContextEngine(bus)
    engine.register_source(build_source(20))

    context = await engine.build_context("benchmark goal")

    latencies = []
    for _ in range(count):
        start = time.perf_counter()
        engine.retrieve(context, limit=5)
        latencies.append((time.perf_counter() - start) * 1000)

    return summarize(latencies)


async def bench_context_graph(count: int) -> dict:
    """Measure context graph generation latency."""
    bus = EventBus()
    await bus.start()
    engine = ContextEngine(bus)
    engine.register_source(build_source(20))

    latencies = []
    for _ in range(count):
        start = time.perf_counter()
        await engine.build_context("benchmark goal")
        latencies.append((time.perf_counter() - start) * 1000)

    return summarize(latencies)


# --- Scheduler benchmarks (AURA-010 §12) ---


async def bench_scheduler_queue_insertion(count: int) -> dict:
    """Measure task queue insertion latency."""
    bus = EventBus()
    await bus.start()
    scheduler = AgentScheduler(bus)

    latencies = []
    for i in range(count):
        start = time.perf_counter()
        await scheduler.submit(Task(name=f"task-{i}"))
        latencies.append((time.perf_counter() - start) * 1000)

    return summarize(latencies)


async def bench_scheduler_dependency_resolution(count: int) -> dict:
    """Measure dependency resolution latency."""
    bus = EventBus()
    await bus.start()
    scheduler = AgentScheduler(bus)

    latencies = []
    for i in range(count):
        first = await scheduler.submit(Task(name=f"first-{i}"))
        await scheduler.submit(Task(name=f"second-{i}", depends_on=[first.id]))

        start = time.perf_counter()
        scheduler.ready_tasks()
        latencies.append((time.perf_counter() - start) * 1000)

    return summarize(latencies)


async def bench_scheduler_scheduling(count: int) -> dict:
    """Measure task scheduling latency (queue to scheduled transition)."""
    bus = EventBus()
    await bus.start()
    scheduler = AgentScheduler(bus)

    async def handler(task: Task) -> TaskResult:
        return TaskResult(success=True)

    scheduler.register_default_handler(handler)

    latencies = []
    for i in range(count):
        task = await scheduler.submit(Task(name=f"task-{i}"))

        start = time.perf_counter()
        scheduler.state_of(task.id)
        await scheduler.run()
        latencies.append((time.perf_counter() - start) * 1000)

    return summarize(latencies)


async def bench_scheduler_cancellation(count: int) -> dict:
    """Measure task cancellation latency."""
    bus = EventBus()
    await bus.start()
    scheduler = AgentScheduler(bus)

    latencies = []
    for i in range(count):
        task = await scheduler.submit(Task(name=f"task-{i}"))

        start = time.perf_counter()
        await scheduler.cancel(task.id)
        latencies.append((time.perf_counter() - start) * 1000)

    return summarize(latencies)


# --- Resource benchmarks (AURA-011 §14) ---


async def bench_resource_allocation(count: int) -> dict:
    """Measure resource allocation decision latency."""
    bus = EventBus()
    await bus.start()
    manager = ResourceManager(bus)

    latencies = []
    for i in range(count):
        task = Task(name=f"task-{i}", payload={"steps": 3})
        start = time.perf_counter()
        allocation = await manager.allocate(task)
        latencies.append((time.perf_counter() - start) * 1000)
        await manager.release(allocation)

    return summarize(latencies)


async def bench_model_selection(count: int) -> dict:
    """Measure model tier selection latency."""
    bus = EventBus()
    await bus.start()
    manager = ResourceManager(bus)

    task = Task(name="task", payload={"steps": 5})
    estimate = manager.estimate_complexity(task)

    latencies = []
    for _ in range(count):
        start = time.perf_counter()
        manager.select_model(estimate)
        latencies.append((time.perf_counter() - start) * 1000)

    return summarize(latencies)


async def bench_context_budget(count: int) -> dict:
    """Measure context budget calculation latency."""
    bus = EventBus()
    await bus.start()
    manager = ResourceManager(bus)

    latencies = []
    for _ in range(count):
        start = time.perf_counter()
        manager.calculate_context_budget(max_tokens=4096, retrieval_depth=3)
        latencies.append((time.perf_counter() - start) * 1000)

    return summarize(latencies)


async def bench_resource_release(count: int) -> dict:
    """Measure resource release latency."""
    bus = EventBus()
    await bus.start()
    manager = ResourceManager(bus)

    allocations = []
    for i in range(count):
        allocations.append(await manager.allocate(Task(name=f"task-{i}")))

    latencies = []
    for allocation in allocations:
        start = time.perf_counter()
        await manager.release(allocation)
        latencies.append((time.perf_counter() - start) * 1000)

    return summarize(latencies)


async def run_all() -> dict:
    """Run every benchmark and report the results."""
    results: dict = {}
    passed = True

    print("Benchmarking session operations...")
    results["session_create"] = await bench_session_create(ITERATIONS)
    results["session_suspend"] = await bench_session_suspend(ITERATIONS)
    results["session_restore"] = await bench_session_restore(ITERATIONS)
    passed &= check("session create", results["session_create"]["p50"], 100)
    passed &= check("session suspend", results["session_suspend"]["p50"], 50)
    passed &= check("session restore", results["session_restore"]["p50"], 200)

    print("Benchmarking context operations...")
    results["context_build"] = await bench_context_build(ITERATIONS)
    results["context_update"] = await bench_context_update(ITERATIONS)
    results["context_retrieval"] = await bench_context_retrieval(ITERATIONS)
    results["context_graph"] = await bench_context_graph(ITERATIONS)
    passed &= check("context build", results["context_build"]["p50"], 250)
    passed &= check("context update", results["context_update"]["p50"], 50)
    passed &= check("context retrieval", results["context_retrieval"]["p50"], 100)
    passed &= check("context graph", results["context_graph"]["p50"], 150)

    print("Benchmarking scheduler operations...")
    results["scheduler_queue_insertion"] = await bench_scheduler_queue_insertion(ITERATIONS)
    results["scheduler_dependency_resolution"] = await bench_scheduler_dependency_resolution(
        ITERATIONS
    )
    results["scheduler_scheduling"] = await bench_scheduler_scheduling(ITERATIONS)
    results["scheduler_cancellation"] = await bench_scheduler_cancellation(ITERATIONS)
    passed &= check(
        "queue insertion", results["scheduler_queue_insertion"]["p50"], 2
    )
    passed &= check(
        "dependency resolution",
        results["scheduler_dependency_resolution"]["p50"],
        5,
    )
    passed &= check("task scheduling", results["scheduler_scheduling"]["p50"], 10)
    passed &= check("task cancellation", results["scheduler_cancellation"]["p50"], 20)

    print("Benchmarking resource operations...")
    results["resource_allocation"] = await bench_resource_allocation(ITERATIONS)
    results["model_selection"] = await bench_model_selection(ITERATIONS)
    results["context_budget"] = await bench_context_budget(ITERATIONS)
    results["resource_release"] = await bench_resource_release(ITERATIONS)
    passed &= check("resource allocation", results["resource_allocation"]["p50"], 5)
    passed &= check("model selection", results["model_selection"]["p50"], 10)
    passed &= check("context budget", results["context_budget"]["p50"], 10)
    passed &= check("resource release", results["resource_release"]["p50"], 5)

    results["all_budgets_met"] = passed
    return results


def main() -> None:
    print("=" * 60)
    print("AURA v0.2 Runtime Kernel Performance Benchmark")
    print("=" * 60)
    results = asyncio.run(run_all())
    print()
    print("Full results:")
    for key, value in results.items():
        print(f"  {key}: {value}")
    print("=" * 60)
    if not results["all_budgets_met"]:
        print("RESULT: one or more performance budgets were NOT met")
        sys.exit(1)
    print("RESULT: all performance budgets met")


if __name__ == "__main__":
    main()
