---
name: verify-aura
description: Drive the real AURA runtime and read its event stream to prove a change behaves correctly. Use after the tests pass and before calling any change to src/aura done.
---

# Verify AURA

AURA is a library, so its user is the code that calls `AURARuntime`. Verify
through that public API, never by setting private state.

## Drive

`python scripts/drive.py --list` shows the scenarios. Each one starts a real
runtime, prints every event in order, and exits non-zero if the outcome is wrong.

| You changed | Run | Look for |
|---|---|---|
| executor, registry, providers | `action` | Created, Validated, Started, Completed, one each, same correlation id |
| governance | `denied` | the denial, and no `ActionStarted` or `ActionCompleted` |
| scheduler | `dag` and `overlap` | dependency order, and each task started once |
| sessions | `session` | one event per transition |
| kernel, event bus | `all` | everything above |

`KNOWN DEFECT` marks a confirmed bug with an open task file. If your change fixes
it, delete its entry in `KNOWN_DEFECTS`.

If no scenario covers your change, add one to `scripts/drive.py`. Watch it fail
with your change reverted, then pass with it restored.

## Attack

Try to break your own change through the public API. Pick what applies:

- two overlapping calls, and the same call twice
- a failure or cancellation in the middle
- `stop()` while work is running
- empty, unknown or malformed input
- one session trying to see another's data

## Evidence

Paste the command and the event lines that prove the claim into the task file and
the PR. "Tests pass" is not evidence of behaviour. If you could not verify
something, say which part and why.
