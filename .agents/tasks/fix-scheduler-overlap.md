# Overlapping run() calls cancel tasks whose dependency is still running

**Goal:** Two overlapping `AgentScheduler.run()` calls finish the whole task graph, with each task run once.
**Done when:** `overlap` is removed from `KNOWN_DEFECTS` and `python scripts/check.py` passes, including a new
regression test for dependent tasks in `tests/unit/scheduler/test_scheduler.py`.
**Not doing:** changing priorities, retries or `shutdown()` semantics.

## Next step

Branch `fix/scheduler-overlap` from `develop`. Write the failing unit test first: `b` depends on `a`, and two
`run()` calls are gathered while `a` is running. Then decide what the second `run()` should do.

## Decisions

- Open: should the second `run()` wait for in-flight work and return its results, or return at once and leave the
  graph to the first? The docstring says "Run all queued tasks to completion", which suggests waiting.

## Tried and ruled out

- "The scenario misuses the API": ruled out. It uses only `submit()` and `run()`, and v0.2.1 claims that
  overlapping runs are supported (F-13).
- "The F-13 tests cover this": ruled out. Both overlap tests use tasks with no dependencies.

## Evidence

Reproduced on the `v0.2.1` tag with `a` and `b` (`b` depends on `a`):

- 1 run: both complete
- 2 runs, started together or 5 ms apart: `a` completes, `b` is cancelled with "Blocked by an unsatisfied dependency"
- 2 runs, the second after `a` finished: both complete

Mechanism: `run()` treats "nothing is ready" as "nothing can ever be ready". While the first call is running `a`,
the second finds no ready task and cancels everything left. If the calls start together it can also cancel `a`
itself, which then completes, so the event stream shows `TaskCancelled` followed by `TaskCompleted` for one task.

<!-- Delete this file in the PR's last commit. Move lasting decisions to adr/. -->
