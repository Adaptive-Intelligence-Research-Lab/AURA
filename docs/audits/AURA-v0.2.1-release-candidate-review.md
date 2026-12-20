# AURA v0.2.1 — Release Candidate Review

**Document ID:** AURA-RC-v0.2.1
**Review date:** 2026-12-20
**Reviewer:** Independent Principal Software Engineer / Distributed Runtime Architect / Release Engineering Reviewer
**Repository:** https://github.com/Adaptive-Intelligence-Research-Lab/AURA
**Branch under review:** `fix/v0.2.0-release-integrity`
**Original release tag:** `v0.2.0` → `ad76180`
**v0.1.0 baseline tag:** `v0.1.0` → `ed00447`

> **Independence statement.** This review was performed against the
> implementation and the test suite, not against the previous audit's
> conclusions. Every claim below was established by executing the
> repository's own tooling against the reviewed code. Where the previous
> audit's conclusion was found to be overstated, that is recorded as a
> correction rather than quietly accepted.

---

## 1. Git Integrity

### 1.1 Observed state

| Item | Value |
|------|-------|
| Branch | `fix/v0.2.0-release-integrity` |
| HEAD | `7e6d8f8` — docs(release): quote the event-bus baseline as a measured range |
| Working tree | Clean at review start; no uncommitted remediation work inherited |
| Upstream | No remote tracking branch for this branch (not pushed) |

Local and remote branches:

```
  develop                       d832149 [origin/develop]
* fix/v0.2.0-release-integrity  7e6d8f8   (no upstream)
  main                          ad76180 [origin/main]
  origin/HEAD -> origin/main
  origin/develop, origin/main, origin/docs/*, origin/feat/*
```

Tags:

```
v0.1.0 | tag object a01e10d | -> ed00447
v0.2.0 | tag object 42a7f91 | -> ad76180
```

### 1.2 Ancestry verification

```
merge-base(HEAD, develop) = d832149
merge-base(HEAD, main)    = d832149
git merge-base --is-ancestor develop HEAD  -> exit 0  (develop IS an ancestor)
git merge-base --is-ancestor main HEAD     -> exit 1  (main is NOT an ancestor)
```

`main` is not an ancestor of the remediation branch. The reason is a single
merge commit:

```
ad76180 parents: ed00447  d832149
ad76180 tree:    f46446ed5c555c39ee56188550e01129a112bad1
d832149 tree:    f46446ed5c555c39ee56188550e01129a112bad1
git diff --stat d832149 ad76180   -> (empty)
git diff --name-only d832149 ad76180 -> (empty)
```

**`ad76180` is a pure merge commit with a tree byte-identical to `d832149`.**
It contributes no content of its own; it exists only to record that
`develop` was merged into `main` for the v0.2.0 release. The remediation
branch was created from `develop` (`d832149`), therefore:

- No commit reachable from the remediation branch is missing from `main`.
- The only commit on `main` absent from the remediation branch is the
  content-free merge `ad76180`.
- `git diff d832149 ad76180` being empty proves the two carry identical
  content, so merging the remediation branch into `main` cannot revert
  anything on `main`.

**Ancestry verdict: sound.** The branch does not need the merge commit
`ad76180` in its history. It is safe to merge forward into `main`, and
equally safe to merge into `develop`, which remains at `d832149`.

### 1.3 History and tag integrity

| Check | Result |
|---|---|
| `v0.1.0` points at `ed00447` | Unchanged |
| `v0.2.0` points at `ad76180` | Unchanged |
| `v0.2.0` annotated tag object intact (tagger, message, signature metadata) | Intact |
| `v0.2.0` contains no remediation work | Confirmed — `git log v0.2.0..HEAD -- src/` shows only the new fix commit |
| History rewritten? | No — `ad76180` and `ed00447` are unmodified ancestors of `origin/main` |
| Working tree contains stray artifacts? | No — probe scripts and the review worktree were removed |

**Note on the `v0.2.0` tag message.** It states *"104 new tests; 266 total
passing"*. Those were the accurate figures **at the time that tag was
created**, and the tag must not be rewritten. The "104" figure was later
shown to be wrong (the true figure is 112) — that correction is recorded
in the CHANGELOG and in the v0.2.0 audit report, not in the historical
tag.

### 1.4 Merge-base recommendation

`d832149` — the merge base with both `main` and `develop`. Merging
`fix/v0.2.0-release-integrity` into either branch is a fast-forward-safe
forward merge with no lost commits.

---

## 2. Review Methodology

The previous audit's report was treated as a set of claims to test, not as
evidence. For each of the four fixes I:

1. Read the actual implementation and traced the control flow by hand.
2. Wrote an **independent** adversarial probe — authored for this review,
   not derived from the branch's own test files — targeting the specific
   invariants named in the review brief plus adjacent paths the branch's
   tests did not cover.
3. Executed the probe against the branch.
4. Where the probe disagreed with the audit's claim, re-ran the same
   scenario against the immutable `v0.2.0` tag to determine whether the
   defect was **introduced by the remediation** or **pre-existing**.
5. Applied a minimal fix only where a genuine defect was confirmed, and
   added permanent regression coverage.

The independent probe ran 17 checks across the four fixes plus four
cross-component scenarios. It found **one defect the branch's own tests
and the previous audit had both missed** (F-13, §4).

---

## 3. Independent Verification of F-01 through F-04

### 3.1 F-01 — Scheduler terminal-state integrity

**Claim under test:** completed tasks cannot regress into cancelled or blocked states; results remain intact.

| Invariant | Result | Evidence |
|---|---|---|
| Completed task does not regress on a second `run()` | **Verified** | `state completed → completed`; `result=(True, {'ok': True}, None)` unchanged |
| Failed task retains state and error | **Verified** | `state failed → failed`; `error 'boom' → 'boom'` |
| Cancelled task retains state | **Verified** | `state=cancelled` after a second run |
| Terminal tasks are not executed again (sequential) | **Verified** | `handler_calls=1` across two sequential `run()` calls |
| Results map agrees with task state | **Verified** | `results[task.id].success is True` |
| Task terminalised *during* a run keeps its state | **Verified** | `completed → completed` |
| **Overlapping `run()` calls do not double-execute** | **DEFECT — F-13** | `handler_calls=2` — see §4 |

**Implementation review.** `run()` now filters terminal tasks out of the
candidate set, and the blocked-task branch skips terminal tasks. This is
correct and minimal. The defect that remained was a *different* code path
— the dispatch race — which the F-01 fix did not and was not intended to
address.

### 3.2 F-02 — Governance fail-closed behaviour

**Claim under test:** unknown policy effects cannot grant access.

| Invariant | Result | Evidence |
|---|---|---|
| Unknown effect on a matching rule denies | **Verified** | `allowed=False`, reason names the unrecognised effect |
| Unknown effect on a **non-matching** rule does not deny unrelated capabilities | **Verified** | `allowed=True` — no false-positive denial |
| Unknown effect given as a non-string value (`12345`) denies | **Verified** | `allowed=False`, reason `unrecognised effect: 12345` |
| `effect=None` denies | **Verified** | `allowed=False`, reason `unrecognised effect: None` |
| Invalid decision is audited | **Verified** | exactly one audit entry, `allowed=False` |
| Invalid decision produces ERROR-level evidence | **Verified** | `logger.error("Governance DENIED: ... unrecognised effect ...")` |
| Valid ALLOW still allows | **Verified** | `allowed=True` |
| Valid DENY still denies | **Verified** | `allowed=False` |
| REQUIRE_CONFIRMATION still flags and allows | **Verified** | `requires_confirmation=True`, `allowed=True` |
| Missing policies follow the documented default | **Verified** | no policy → `default_policy` applies |
| Malformed policy data cannot bypass governance | **Verified** | every malformed effect observed denies |

**Additional permissive-path hunt (beyond the branch's coverage).** I
specifically searched for other unknown-enum or unknown-string paths that
could produce permissive behaviour:

| Path tested | Result |
|---|---|
| `GovernanceGate(default_policy=...)` with `'ALLOW'`, `'Deny'`, `''`, `None`, `'garbage'` | **All rejected at construction** with `ValueError("Invalid policy: ... Must be 'allow' or 'deny'.")` |
| `PolicyRule(effect=...)` with `'bogus'`, `None`, `12345`, `''` | Accepted at construction — no validation on the model |

`PolicyRule` does not validate its effect, so the **gate's runtime check
is the only defence layer**. That is the correct place for the control:
the model is a plain dataclass that may legitimately be populated from
YAML or a config file, and a malformed value must be rejected where the
decision is made. With F-02 applied, every malformed effect observed
denies. No permissive path was found.

**Resolution order re-verified** (unchanged from v0.1): explicit deny →
registered policies → default policy. `_check_policies` returns `None`
when no rule matches, so a non-matching rule never influences the
outcome — confirmed by the non-matching-rule test above.

### 3.3 F-03 — Dependency-state validation

**Claim under test:** failed and cancelled dependencies cannot be silently accepted.

| Invariant | Result | Evidence |
|---|---|---|
| Failed dependency rejected at submit | **Verified** | `ValueError: ... is failed and can never complete` |
| Cancelled dependency rejected at submit | **Verified** | `ValueError: ... is cancelled and can never complete` |
| Completed dependency still accepted | **Verified** | accepted, state `queued` — guards against over-correction |
| Missing dependency rejected | **Verified** | `ValueError: Unknown dependency ...` (pre-existing) |
| Dependency state changed *after* submission | **Verified** | dependency cancelled post-submit → dependent becomes `cancelled`, does not execute, no stuck `queued` state |

The post-submission case is the one the branch's own tests did not cover.
It behaves correctly: the dependent is cancelled during `run()` with
`"Blocked by an unsatisfied dependency"` and never executes.

### 3.4 F-04 — Scheduler shutdown

**Claim under test:** shutdown prevents new work and leaves consistent states.

| Invariant | Result | Evidence |
|---|---|---|
| New work rejected after shutdown | **Verified** | `RuntimeError("Scheduler has been shut down")` |
| Queued work cannot execute after shutdown | **Verified** | `executed=[]`, task `cancelled` |
| `shutdown()` then `run()` executes nothing | **Verified** | `executed=[]` |
| Shutdown while a task is *running* leaves a consistent state | **Verified** | task ends `completed`; no exception; `run()` returned its results |
| Cancellation and shutdown do not create inconsistent states | **Verified** | running task → `completed`; queued task → `cancelled` with `success=False` |
| `cancel()` after shutdown does not raise | **Verified** | returns `True` without error |
| Shutdown is idempotent | **Verified** | second call succeeded, state unchanged |
| Runtime shutdown propagates to the scheduler | **Verified** | `runtime.stop()` → queued task `cancelled`; `stop()` remains idempotent |

**Observation on running work.** `shutdown()` cancels tasks that are
*not* in a terminal state, including a task currently executing. In
practice the executing task completes normally, because the cancellation
is recorded in `self._cancelled` but the in-flight `await` is not
interrupted. The final state is `completed`, which is consistent. A
reader might expect the running task to end `cancelled`; the implemented
semantics are "in-flight work is allowed to finish, queued work is
cancelled". This is documented here so the behaviour is not mistaken for
a defect.

---

## 4. Additional Risks Discovered

### F-13 — Overlapping `run()` calls execute a task twice

**Severity:** Medium
**Component:** `src/aura/runtime/scheduler/scheduler.py`
**Status:** **Fixed in this review**
**Origin:** Pre-existing at tag `v0.2.0`. **Not** introduced by the F-01 remediation.

#### Description

`run()` selects ready tasks with `_ready_tasks()`, which selects any task
whose state is `QUEUED` and whose dependencies are satisfied. The state
was only transitioned to `SCHEDULED` later, inside `_execute()`. Between
selection and execution there is an `await` boundary.

Two overlapping `run()` calls can therefore both select the same queued
task before either has claimed it, and both execute it.

#### Evidence

Against `fix/v0.2.0-release-integrity` before this review's fix:

```
[FAIL] A concurrent run() calls do not double-execute -- handler_calls=2
```

Against the immutable `v0.2.0` tag, same scenario:

```
v0.2.0 handler_calls = 2
v0.2.0 state = completed
```

The same defect is present at the release tag, which establishes it is
pre-existing rather than a regression from the remediation branch.

The final task state is still `completed` and the recorded result is
correct — the corruption is bounded. **The damage is in the side effects:
the task body ran twice.** For any handler that mutates external state —
writing a file, charging an account, sending a message — that is a
duplicate-execution bug, not merely a bookkeeping one.

#### Root cause

Task claiming was not atomic with task selection. `_ready_tasks()`
performed no state transition, so selection and claiming were separated by
an `await`.

#### Remediation

`run()` now claims the dispatched batch before awaiting it:

```python
batch = ready[: self._max_concurrency]
remaining = ready[self._max_concurrency :]

# Claim the dispatched tasks before awaiting them. The claim is what
# makes dispatch atomic with respect to a concurrent run(): without it,
# two overlapping run() calls could select the same queued task and
# execute it twice.
for task_id in batch:
    self._tasks[task_id].state = TaskState.SCHEDULED.value

completed = await asyncio.gather(
    *(self._execute(task_id) for task_id in batch),
    return_exceptions=False,
)
```

There is no `await` between `_ready_tasks()` returning and the claim
loop, so under cooperative scheduling the claim cannot interleave with
another `run()`'s selection.

**A note on an intermediate attempt that was rejected.** Claiming inside
`_ready_tasks()` was tried first and is wrong: it marked the *entire*
ready set as `SCHEDULED`, including tasks beyond the concurrency limit
that are held in `remaining` for a later batch. Those tasks were then
excluded from the next `_ready_tasks()` call, so only the first batch
ever ran — the suite's `test_concurrent_submissions_all_complete`
regressed to 8 of 50 successful. The claim was moved to dispatch time,
where only the tasks actually dispatched are claimed. This is recorded
because the rejected approach looks equivalent at a glance.

#### Verification

Two permanent regression tests in
`tests/unit/scheduler/test_scheduler.py`:

- `test_concurrent_runs_do_not_double_execute` — two overlapping `run()`
  calls invoke the handler exactly once, and the task ends `completed`
  with an intact result.
- `test_concurrent_runs_execute_every_task_once` — 30 tasks across two
  overlapping `run()` calls are each executed exactly once, all end
  `completed`, and the union of both runs' results covers all 30.

Additionally, a stress run of **30 trials × 12 tasks × 3 concurrent
`run()` calls** reported **0 anomalies** (no duplicate executions, no
non-`completed` final states).

The event ordering `TaskCreated → TaskQueued → TaskScheduled → TaskStarted
→ TaskCompleted` was re-verified after the change and is unchanged.

### 4.1 Corrected claim in the v0.2.0 audit report

The v0.2.0 audit report §5.3 asserted:

> *"**No duplicate execution** was found: the handler invocation count is
> exactly 1 per task even across repeated `run()` calls."*

That claim was verified against **sequential** `run()` calls only. It is
too strong, and F-13 disproves it for overlapping calls. The report has
been corrected in place with a dated correction block pointing to this
review, so the original audit's record is corrected rather than silently
overwritten.

### 4.2 Other interaction risks examined — no defects found

| Interaction | Result |
|---|---|
| Scheduler ↔ Runtime Kernel shutdown ordering | `scheduler.shutdown()` runs before `event_bus.stop()`, so `TASK_CANCELLED` events are still deliverable. Correct. |
| Scheduler ↔ SessionManager | No shared state; `SessionManager` never touches the scheduler. No interaction risk. |
| Scheduler ↔ Governance | No interaction; governance is evaluated in the execution path, not the scheduling path. |
| Governor ↔ Runtime Kernel | `GovernanceGate` is consulted per `execute()` call against live state. A deny registered after an earlier allow still denies. No stale authorisation. |
| Event ordering across the four subsystems | Unchanged; `TASK_SCHEDULED` still publishes between `TASK_QUEUED` and `TASK_STARTED`. |
| API compatibility | No public signature removed or narrowed. `shutdown()` and `_is_terminal()` are additions; `submit()` raises a new exception type only in a previously-undefined situation. |
| Resource leaks | The scheduler holds no background tasks, timers or threads. `shutdown()` introduces none. No leak. |
| Deadlocks | None. `run()` always makes progress: a dependency cycle yields zero ready tasks and falls through to the blocked branch. |
| Logging / audit regressions | The F-02 denial is logged at `ERROR` and recorded in the audit trail. Allow and deny decisions both produce exactly one audit entry. |
| Unexpected exceptions | The new `submit()` guards raise `ValueError` and `RuntimeError`, both documented in the docstring's `Raises` section. |

---

## 5. Test Results from Current HEAD

All results below were produced by executing the commands against the
reviewed working tree. **No prior result was reused.**

### 5.1 Collection

```
$ pytest --collect-only -q
282 tests collected in 0.19s
```

### 5.2 Full suite

```
$ pytest -q
282 passed in 0.68s
```

| Measure | Value |
|---|---|
| Collected | 282 |
| Passed | 282 |
| Failed | 0 |
| Skipped | 0 |
| Errors | 0 |
| XFailed | 0 |
| Environment | Windows, Python 3.11.0, pytest 9.1.1, pytest-asyncio 1.4.0 (mode=auto) |

### 5.3 Static analysis

```
$ ruff check src/ tests/
All checks passed!

$ mypy src/aura/ --ignore-missing-imports
Success: no issues found in 43 source files
```

### 5.4 QA probe

```
$ python qa_probe.py
15/15 probes passed
```

### 5.5 v0.2.0 benchmarks

```
$ python benchmarks/kernel/benchmark_runtime_kernel.py
  [PASS] session create: p50=0.0134ms (budget < 100ms)
  [PASS] session suspend: p50=0.0059ms (budget < 50ms)
  [PASS] session restore: p50=0.0099ms (budget < 200ms)
  [PASS] context build: p50=0.0663ms (budget < 250ms)
  [PASS] context update: p50=0.0622ms (budget < 50ms)
  [PASS] context retrieval: p50=0.0021ms (budget < 100ms)
  [PASS] context graph: p50=0.0656ms (budget < 150ms)
  [PASS] queue insertion: p50=0.0122ms (budget < 2ms)
  [PASS] dependency resolution: p50=0.8339ms (budget < 5ms)
  [PASS] task scheduling: p50=0.0872ms (budget < 10ms)
  [PASS] task cancellation: p50=0.0052ms (budget < 20ms)
  [PASS] resource allocation: p50=0.0135ms (budget < 5ms)
  [PASS] model selection: p50=0.0003ms (budget < 10ms)
  [PASS] context budget: p50=0.0005ms (budget < 10ms)
  [PASS] resource release: p50=0.0062ms (budget < 5ms)
  all_budgets_met: True
RESULT: all performance budgets met
```

### 5.6 v0.1.0 compatibility

Run in a detached worktree at tag `v0.1.0`, with `PYTHONPATH` isolation so
the v0.1.0 source is measured rather than the working tree's:

```
$ pytest -q
154 passed in 0.35s
```

The two v0.1.0 assertions that differ against v0.2.0 remain the two
intentional changes — the version bump and the 23 added event types.

---

## 6. Compatibility Assessment

**No breaking changes.** Every change to a v0.1.0 surface remains
additive.

| Surface | Change | Compatible |
|---|---|---|
| `AURARuntime()` | optional `AuraConfig` added | Yes |
| `health()` | v0.1 keys retained; `sessions`/`scheduler`/`resources` added | Yes |
| `health()` before `initialize()` | raises → returns status dict | **Deliberate change**, documented in the v0.2.0 audit; no v0.1 test depends on it |
| `EventType` | 9 → 32 members | Yes, additive |
| `GovernanceGate.check()` | optional `GovernanceContext` added | Yes |
| `GovernanceDecision` | optional fields added | Yes |
| `AgentScheduler.submit()` | raises `ValueError` for an unsatisfiable dependency; `RuntimeError` after shutdown | Yes — previously undefined situations now rejected explicitly |
| `AgentScheduler.run()` | terminal tasks skipped; batch claimed before dispatch | Yes — same signature, same return type |
| `AgentScheduler.shutdown()` | new method | Yes, additive |
| `AURARuntime.stop()` | now invokes `scheduler.shutdown()` | Yes — additive behaviour on an existing method |
| `CapabilityProvider`, `Action`, `AuraConfig`, `EventBus` | unchanged | Yes |

**v0.1.0 suite:** 154/154 passing against the immutable tag. No v0.1.0
source file was modified by this remediation work.

---

## 7. Documentation Assessment

| Document | Assessment |
|---|---|
| `README.md` | Test count corrected to the verified figure with a category split. Baseline throughput quoted as a measured range. Accurate. |
| `CHANGELOG.md` | New-test count corrected to 112 with the decomposition. A `Fixed` section documents F-01–F-03. A `Compatibility` note records the v0.1.0 re-verification. Accurate. |
| `ROADMAP.md` | Test count corrected. Accurate. |
| `adr/ADR-001-runtime-kernel-composition.md` | Verification table updated; the record that the original 258 figure was incorrect is retained so the correction is traceable. Accurate. |
| `docs/audits/AURA-v0.2.0-final-integrity-audit.md` | All 12 findings carry severity, evidence, root cause, remediation, verification and limitations. **One over-strong claim (§5.3, "no duplicate execution") has been corrected in place** with a dated correction block. Test counts updated to 282. Accurate. |
| `docs/architecture/runtime/AURA-012.5_...md` | Carries no test-count or benchmark claims; its implementation note accurately states which services are implemented and that cognitive services are out of scope. Accurate. |

**Benchmark documentation — measurements vs targets.** The architecture
documents specify budgets (targets); the benchmark script prints measured
p50/p95/p99 values against them and derives `all_budgets_met` by
comparison. The README quotes measured p50 values, and the audit report
separates measured results from architecture targets and states which
claims are unverified. The distinction is maintained. The event-bus
throughput figure is now quoted as a range (256,803–260,695 eps) because
repeated runs on an unchanged tree differ by ~1.5% — a single-point
figure would imply precision the measurement does not have.

**No v0.2.0 research artefacts exist** (release review, evidence report,
architectural retrospective) where v0.1.0 has all three. This remains open
and requires maintainer authorship — a release review carries an approval
sign-off that cannot be produced on the maintainers' behalf.

---

## 8. Remaining Limitations

Carried forward from the v0.2.0 audit and unchanged by this review. None
is a defect; each is a boundary of what v0.2.0/v0.2.1 implements.

| Limitation | Status |
|---|---|
| `REQUIRE_CONFIRMATION` surfaces a flag; the runtime does not block on it | Intended only — enforcement is the caller's responsibility |
| Session timeout is a caller-invoked predicate, not an autonomous timer | Intended only |
| Context compression removes by declared priority, not measured content size | Partial — root node preserved, bounded and deterministic |
| Model-tier selection is a declared-signal heuristic, not learned | Not implemented — documented as such |
| Only `InMemoryContextSource` ships; no production context source | Not implemented — v0.3.0 scope |
| Learning, reasoning, planning, reflection absent | Not implemented — v0.3.0 scope |
| The governance gate is stateless with respect to action identity | Correct for a policy gate; not a nonce mechanism |
| No v0.2.0 research artefacts | Open — requires maintainer authorship |
| `gh` CLI token invalid | Open — `gh auth login` required |
| Branch protection on `main` not inspected | Out of repository reach |
| No load/soak testing, no property-based testing, no external threat model | Audit boundary of the previous exercise; unchanged |

**Newly introduced by this review:** none. The F-13 fix adds no new
public surface beyond what the branch already introduced.

---

## 9. Recommended Merge Target

**Recommended: `develop`, then promote to `main` via a release PR.**

Rationale, grounded in the ancestry analysis in §1.2:

- `develop` is at `d832149`, which is the merge base with the branch.
  Merging there is a clean forward merge with no content conflict and no
  lost commits.
- `main` carries `ad76180`, a content-free merge commit. Merging the
  branch directly into `main` would also be safe — the trees are
  identical — but it bypasses the repository's established convention,
  under which `develop` is the integration branch and `main` is
  advanced by a release pull request. That convention is what the CI
  workflow's `pull_request` trigger on both branches relies on.
- Because `develop` and `main` currently hold identical trees, promoting
  `develop` to `main` afterwards produces a release PR whose diff is
  exactly the remediation work.

**Conditions on the merge**

1. Do **not** use `--delete-branch` on the release PR. PR #3 used it and
   it deleted the remote `develop` branch, because `develop` was the PR's
   head. The feature branch may be deleted; `develop` must not.
2. Wait for the CI workflow to pass on the release PR before merging.
3. After merging to `develop`, open a `develop` → `main` PR, merge it
   with a merge commit, and **move the `v0.2.0` tag forward only by
   creating a new `v0.2.1` tag** — `v0.2.0` must remain at `ad76180`.

---

## 10. Release Readiness Decision

# APPROVED WITH CONDITIONS

The remediation branch is **technically safe to merge**, and a **v0.2.1
patch release is justified**. Three High/Medium-severity runtime defects
found by the previous audit (F-01, F-02, F-03) are confirmed fixed and
independently verified, and this review found and fixed a fourth
(F-13) that both the branch's tests and the previous audit had missed.

The conditions are process and documentation matters, not code concerns.

### Conditions

| # | Condition | Rationale |
|---|-----------|-----------|
| 1 | Merge into `develop` first; promote to `main` via a release PR | Follows the repository's established convention; §9 |
| 2 | Do not use `--delete-branch` on the release PR | It deleted the remote `develop` branch during the v0.2.0 release |
| 3 | Wait for CI to pass on both PRs before merging | The three CI jobs are the only independent execution of the validation pipeline |
| 4 | Create `v0.2.1` as a **new** tag; leave `v0.2.0` at `ad76180` | Rewriting or moving a release tag is forbidden |
| 5 | Do not publish a GitHub Release without explicit maintainer authorisation | Publishing is outside this review's scope |
| 6 | Record the v0.2.1 changelog entry from §11 | The release notes must describe what actually changed, including F-13 |
| 7 | Run `gh auth login` before relying on the `gh` CLI | The stored token is invalid |
| 8 | Author the v0.2.0 release review and evidence report, or accept their absence explicitly | They carry maintainer approval that cannot be produced here |

### Basis for approval

- **Git integrity:** sound. The merge base is `d832149` for both `main`
  and `develop`; `ad76180` is content-free and provably identical in
  tree; both historical tags are untouched.
- **Independent verification:** 17/17 adversarial checks pass, including
  paths the branch's own tests did not cover (non-matching malformed
  rule, non-string and `None` effects, dependency state changed after
  submission, shutdown during a running task, `cancel()` after shutdown,
  shutdown-then-run, runtime-level shutdown propagation).
- **One genuine defect found and fixed:** F-13, with two permanent
  regression tests and a 30-trial stress run showing 0 anomalies.
- **Validation at current HEAD:** 282 collected / 282 passed, ruff clean,
  mypy clean on 43 files, 15/15 QA probes, all 16 performance budgets
  met, and 154/154 v0.1.0 tests passing against the immutable tag.
- **Compatibility:** no breaking changes; all v0.1.0 changes additive.
- **Documentation:** accurate after the corrections described in §7,
  including an in-place correction of the previous audit's over-strong
  "no duplicate execution" claim.

### What approval does not assert

Approval covers the code and the documentation as reviewed at this HEAD.
It does not assert that the audit boundaries of §8 were exhausted, that
the open items of §8 have been resolved, or that any GitHub-side
publishing action has been performed — none has.

---

## 11. Proposed v0.2.1 Changelog Entry

*Proposed content for `CHANGELOG.md`. Not applied by this review.*

```markdown
## [0.2.1] - Unreleased

A patch release remediating defects found by the v0.2.0 final release
integrity audit and the independent v0.2.1 release candidate review.
No new features are introduced and no public API is removed.

### Fixed

- **Scheduler preserves terminal task state across repeated runs** — a
  second `run()` previously replaced a completed task's successful
  result with a spurious "Blocked by an unsatisfied dependency" failure
  and regressed its state from completed to cancelled. Terminal tasks
  are now excluded from the candidate set and skipped in the blocked
  branch.
- **Scheduler executes a task exactly once under overlapping runs** —
  two concurrent `run()` calls could both select the same queued task
  and execute it twice, duplicating its side effects. The dispatched
  batch is now claimed before it is awaited, making dispatch atomic
  with respect to a concurrent run(). This defect was present in v0.2.0.
- **Scheduler rejects unsatisfiable dependencies at submit time** —
  depending on a task that has already failed or been cancelled is now
  rejected rather than accepted and silently cancelled later.
- **Scheduler supports clean shutdown** — `AgentScheduler.shutdown()`
  cancels every task that has not reached a terminal state and refuses
  new submissions. `AURARuntime.stop()` invokes it, so no work is left
  in flight across a runtime shutdown.
- **Governance fails closed on a malformed policy** — a rule whose effect
  is not `allow`, `deny`, or `require_confirmation` is now denied,
  logged at ERROR level, and recorded in the audit trail instead of
  silently permitting execution.

### Changed

- `AgentScheduler.submit()` raises `ValueError` for a dependency that can
  never complete, and `RuntimeError` after the scheduler has been shut
  down.
- `AURARuntime.stop()` cancels in-flight scheduler work before stopping
  the event bus.

### Added

- **16 regression tests** covering the defects above, taking the suite
  from 266 to 282. No test was removed, weakened, or skipped.

### Compatibility

- v0.1.0 public API and behaviour unchanged — no breaking changes.
- v0.1.0 suite re-verified against the immutable `v0.1.0` tag: 154/154
  passing. The only two v0.1.0 assertions that differ against v0.2.1
  are the intentional version bump and the 23 added event types.
- All v0.1 surface changes are additive: a new optional parameter, a new
  optional field, or a new dictionary key.

### Audit

- Full findings, evidence, and remediation record:
  `docs/audits/AURA-v0.2.0-final-integrity-audit.md`
- Independent release candidate review, including the concurrency defect
  found by this review:
  `docs/audits/AURA-v0.2.1-release-candidate-review.md`
```

---

*End of release candidate review.*
