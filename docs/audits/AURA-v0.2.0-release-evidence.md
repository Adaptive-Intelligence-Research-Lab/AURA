# AURA v0.2.0 — Release Evidence Report

**Document ID:** AURA-EVIDENCE-v0.2.0
**Prepared:** 2026-12-21
**Prepared by:** Principal Release Engineer (integration-readiness review)
**Subject:** The v0.2.0 release, as it stood at the immutable tag `v0.2.0`
**Baseline commit:** `ad76180` (tag `v0.2.0`)
**v0.1.0 compatibility baseline:** `ed00447` (tag `v0.1.0`)
**Status:** Reconstructed retroactively. **This is not a contemporaneous release report.**

---

## 1. Why This Document Exists

The v0.2.0 release shipped **without** a release evidence report. This was
recorded as finding **F-12** in the v0.2.0 final integrity audit
(`docs/audits/AURA-v0.2.0-final-integrity-audit.md`, §4, F-12), classified
**Informational** and left **Open**. v0.1.0 has both an evidence report and
a release review; v0.2.0 has neither.

This document closes that gap. It was written **after** the remediation work,
against the **immutable v0.2.0 tag**, whose content cannot change.

### 1.1 The rule this document follows

Nothing in this report may present a post-remediation measurement as though
it were an original v0.2.0 measurement. Every evidence row is tagged with the
condition under which it was obtained:

- **`@ v0.2.0 tag`** — measured against tag `v0.2.0` in an isolated
  detached worktree. This is the only category that describes the v0.2.0
  release as it was actually shipped.
- **`@ HEAD`** — measured against the remediation branch `31b158a`.
- **Historical claim** — asserted at release time and not independently
  reconstructible today. These are listed as unverified, not as fact.

## 2. Method

All v0.2.0 evidence was re-measured from the immutable tag:

```
git worktree add .v020_check v0.2.0
$env:PYTHONPATH="<worktree>/src"
python -m pytest <worktree>/tests -q
python -m ruff check <worktree>/src <worktree>/tests
python -m mypy <worktree>/src/aura --ignore-missing-imports
python qa_probe.py
```

The `PYTHONPATH` isolation is mandatory. Without it the editable install
resolves `aura` to the working tree's `src/`, so a "v0.2.0" measurement would
silently measure post-remediation code. This failure mode was identified and
corrected during the original v0.2.0 audit and is restated here because it
governs the credibility of every number in §4.

The worktree was removed after measurement; the repository working tree was
not modified by this procedure.

## 3. What the v0.2.0 Release Actually Contained

| Item | Value at tag `v0.2.0` |
|------|------------------------|
| Commit | `ad76180` — "Merge pull request #3 from develop" |
| Tag type | Annotated (`git cat-file -t v0.2.0` → `tag`) |
| Tag target | `ad76180d85eb73a194eae087d7eeda84ae542283` |
| Parent branch | `develop` @ `d832149` |
| Merge PRs | #2 (feature → develop), #3 (develop → main) |
| Working tree at release | Clean |
| Runtime subsystems | SessionManager, ContextEngine, AgentScheduler, ResourceManager, GovernanceGate, AURARuntime kernel |
| `pyproject.toml` version | `0.2.0` |
| `RuntimeConfig().version` | `0.2.0` |
| `aura.__version__` | `0.1.0`  ← inconsistent; see §7 F-14 |

## 4. Evidence Measured at the v0.2.0 Tag

This is the evidence describing the release as it shipped.

| # | Measure | Value at tag `v0.2.0` | Status |
|---|---------|------------------------|--------|
| 4.1 | Tests collected | 266 | Measured |
| 4.2 | Tests passed | 266 | Measured |
| 4.3 | Tests failed | 0 | Measured |
| 4.4 | Tests skipped | 0 | Measured |
| 4.5 | Test errors | 0 | Measured |
| 4.6 | `ruff check src/ tests/` | exit 0 — "All checks passed!" | Measured |
| 4.7 | `mypy src/aura/` | exit 0 — "Success: no issues found in 43 source files" | Measured |
| 4.8 | QA probe | 15/15 passed | Measured |
| 4.9 | v0.1.0 suite against v0.1.0 source | 154/154 passed | Measured |
| 4.10 | v0.1.0 suite against v0.2.0 source | 152/154 passed, 2 intentional differences | Measured |
| 4.11 | Kernel benchmark budgets | all 16 met (`all_budgets_met: True`) | Measured |
| 4.12 | Event bus benchmark | 255,017–258,074 eps; p50 4.5 µs, p99 5.6 µs | Measured |

**Interpretation.** At the tag, the v0.2.0 release was **green on every
mechanical gate**: tests, lint, type check, QA probe and all 16 architecture
performance budgets. Every one of those gates passed on the release day and
still passes on the same code today.

**This is precisely why the mechanical gates did not catch the defects.** The
v0.2.0 suite was green because it did not test for the conditions that were
broken. A green suite at the tag is evidence about *coverage*, not about
*correctness*.

## 5. Defects Present in the v0.2.0 Release

Each defect below was **reproduced against the immutable tag** during this
review, so the v0.2.0 release is now demonstrably not defect-free.

| # | Finding | Severity | Present @ v0.2.0 | Fixed @ HEAD | Reproduction |
|---|---------|----------|------------------|--------------|--------------|
| 5.1 | **F-01** — a second `run()` destroyed a completed task's recorded result and regressed its state `completed` → `cancelled` | High | **Yes** | Yes | State `completed`→`cancelled`, result success `True`→`False` after a second `run()` |
| 5.2 | **F-02** — a malformed governance policy effect was **allowed** instead of denied (fail-open) | High | **Yes** | Yes | `allowed=True` with reason "Allowed by policy … rule …" |
| 5.3 | **F-03** — `submit()` accepted a dependency that had already failed and could never complete | Medium | **Yes** | Yes | `submit()` accepted the task instead of raising `ValueError` |
| 5.4 | **F-04** — the scheduler had no shutdown mechanism; in-flight work was not cancellable at runtime stop | Medium | **Yes** | Yes | `hasattr(scheduler, "shutdown")` → `False` |
| 5.5 | **F-13** — overlapping `run()` calls executed the same task multiple times, duplicating handler side effects | Medium | **Yes** | Yes | 3 concurrent `run()` calls → **every task executed 3×** |

**F-13 note.** The 3× execution count is not a coincidence: three overlapping
`run()` calls each selected the full ready set and each executed it, because
`_ready_tasks()` performed no state transition and the `SCHEDULED` transition
happened later inside `_execute()`, after an `await`. The defect was
**pre-existing at tag `v0.2.0`** and was **not introduced by the F-01
remediation**. The F-01 fix happened to touch adjacent code without
introducing it.

**F-13 severity note.** Classified Medium rather than High because the
observable state after execution remained correct; the damage is duplicated
*side effects* in user handlers, not corrupted scheduling state. The
duplication is unbounded in principle — N overlapping `run()` calls produce N
executions per task.

### 5.1 The QA probe passed at the tag

The v0.2.0 QA probe reported **15/15 passed at tag `v0.2.0`** and reports
**15/15 passed at HEAD**. Identical results across a tree that contains five
confirmed defects and a tree that contains none of them. The probe never
covered overlapping scheduler dispatch. Its passing result at the tag is
therefore evidence of a **coverage gap**, not evidence of correctness.

## 6. Evidence Measured After Remediation (NOT v0.2.0 Evidence)

The following was measured against the remediation branch `31b158a` and
describes **v0.2.1 candidate behaviour**, not the v0.2.0 release.

| # | Measure | @ v0.2.0 tag | @ HEAD (v0.2.1 candidate) |
|---|---------|--------------|---------------------------|
| 6.1 | Tests collected / passed | 266 / 266 | 282 / 282 |
| 6.2 | `ruff check` | exit 0 | exit 0 |
| 6.3 | `mypy src/aura/` | exit 0 (43 files) | exit 0 (44 files) |
| 6.4 | QA probe | 15/15 | 15/15 |
| 6.5 | Kernel benchmark | all budgets met | all budgets met |
| 6.6 | Event bus benchmark | 255,017–258,074 eps | 255,017–258,074 eps |
| 6.7 | F-01 / F-02 / F-03 / F-04 | present | fixed |
| 6.8 | F-13 double execution | present (3×) | fixed (1×) |
| 6.9 | v0.1.0 suite vs current source | 152/154 | 152/154 (same 2 intentional) |

**The +16 test delta (266 → 282)** is the regression suite for F-01 through
F-04 and F-13. No test was removed, weakened, or skipped.

**Note on 6.5/6.6.** The benchmark figures at the tag and at HEAD are
presented identically because the benchmarks exercise the event bus, context
engine, resource manager and kernel lifecycle — not the scheduler dispatch
path or the governance evaluation path that F-01, F-02, F-03, F-04 and F-13
affect. Benchmark parity does **not** evidence that the scheduler and
governance defects were present in a way the benchmarks could detect. It
means the benchmarks do not cover them.

## 7. Historical Claims That Cannot Be Independently Reconstructed

The following were asserted around the v0.2.0 release but cannot be
reconstructed from the repository today. They are recorded as **unverified**
and are not relied upon anywhere in this report.

| # | Claim | Status |
|---|-------|--------|
| 7.1 | The exact test count, lint and type-check results **as observed on the release day** | **Unverified.** §4 re-measures the tag today; the tag is immutable so the code is identical, but the original run's environment (OS, dependency versions) is not recorded in the repository. |
| 7.2 | The original benchmark figures | **Unverified as originally published.** The current §4 figures are re-measured on the reviewer's host. The original numbers may differ by host. |
| 7.3 | The original event-bus throughput figure quoted in the v0.2.0 audit as a single point value | **Superseded.** Now quoted as the measured range 255,017–258,074 eps, because the single value was not reproducible as presented. |
| 7.4 | The original v0.1.0 baseline figures quoted in the v0.2.0 audit | **Superseded.** Re-measured: 154/154 at tag `v0.1.0`, 152/154 against v0.2.0 source with 2 intentional differences. |
| 7.5 | The v0.2.0 release date | **Not independently confirmed.** `CHANGELOG.md` records `## [0.2.0] - 2026-12-20`; the tag's own annotation date was not verified against the release date. |
| 7.6 | Whether the v0.2.0 GitHub Release object was ever created | **Unverified.** GitHub-side release objects are not recorded in the repository. |
| 7.7 | The original reviewer/auditor identity for the v0.2.0 release | **Unverified.** No contemporaneous release review exists. |

## 8. Corrections Made by Later Audits

| # | Correction | Source |
|---|------------|--------|
| 8.1 | Event-bus throughput restated as a measured range rather than a single point value | v0.2.1 release candidate review, §5.5 |
| 8.2 | v0.1.0 baseline figures re-measured against the immutable tag | v0.2.0 audit §6.1–6.2 |
| 8.3 | Release metadata corrected across README, CHANGELOG and the audit report | commit `f0d5c60` |
| 8.4 | The §11 changelog proposal's test count corrected from 15 to **16** after counting the actual regression tests | v0.2.1 release candidate review |
| 8.5 | The F-13 concurrency defect discovered — **not present in the original v0.2.0 audit** | v0.2.1 release candidate review, §4 |
| 8.6 | The v0.1.0 compatibility difference named precisely: it is `RuntimeConfig().version`, **not** `aura.__version__` | this report, §9.2 |
| 8.7 | The scheduler claim is documented as **not** a lock, with the single-threaded asyncio assumption stated explicitly | this report, §9.3 |

## 9. Open Findings Not Closed by This Report

### 9.1 F-12 is now addressed in form

F-12 recorded the absence of a v0.2.0 evidence report. This document supplies
one, reconstructed against the immutable tag. **F-12 remains Open as a
release-process observation**: the original v0.2.0 release genuinely shipped
without this artifact, and no reconstruction can change that history. The
corrective action is that future releases produce this document
contemporaneously.

### 9.2 F-14 — Version metadata disagreement (new finding)

Not covered by any prior audit. Discovered during this review.

> **Status: RESOLVED in v0.2.1.** The table below records the state **as it
> was at tag `v0.2.0`** and is preserved unchanged as historical evidence.
> The remediation and the resulting version architecture are documented in
> `docs/audits/AURA-v0.2.1-final-release-freeze.md` §2–§4. The original
> disposition — "not remediated in this branch" — applied at the time this
> document was written and was superseded by explicit authorization for the
> v0.2.1 release freeze.

| Field | Value at tag `v0.2.0` | Value at HEAD |
|-------|------------------------|--------------|
| `pyproject.toml` `version` | `0.2.0` | `0.2.0` |
| `RuntimeConfig().version` | `0.2.0` | `0.2.0` |
| `aura.__version__` | **`0.1.0`** | **`0.1.0`** |

**Impact.** `import aura; aura.__version__` reports `0.1.0` on a v0.2.x
codebase. A consumer checking the runtime version sees the wrong release. The
installed distribution metadata also reports `0.1.0` because the editable
install was resolved from the stale `__init__` value at install time.

**Status at the time of writing.** **Pre-existing at tag `v0.2.0`** — not
introduced by the remediation, and not caught by the v0.2.0 audit or the
v0.2.1 release candidate review.

**Disposition at the time of writing.** *Not remediated in this branch.*
Changing a published version string is a release decision, not an audit
finding to be silently patched into a remediation branch. It is raised for
explicit maintainer direction and is listed as a blocker candidate in the
integration readiness report.

**Resolution.** The recommendation above was adopted for v0.2.1. A single
canonical declaration now exists in `src/aura/_version.py`; every runtime
surface and the build metadata derive from it, and 20 version-integrity
tests plus 7 packaging tests lock the arrangement in place. The
`aura.__version__` value is now `0.2.1`.

**Note on the two additional surfaces found during the root-cause analysis.**
The F-14 root-cause work subsequently established that the v0.2.0 release
carried **six** version declarations, not three. `SessionMetadata.runtime_version`
held `0.2.0` and the `core.system_info` capability reported `0.1.0` — the
same stale value as `aura.__version__`. The full inventory is in
`docs/audits/AURA-v0.2.1-final-release-freeze.md` §2.

### 9.3 The scheduler claim is not a lock

The F-13 fix relies on there being **no `await`** between `_ready_tasks()`
returning and the claim loop that transitions the batch to `SCHEDULED`. It is
not a lock and does not provide atomicity across threads or across event
loops.

A search of `src/` for `run_in_executor`, `to_thread`, `ThreadPool`,
`threading.`, `multiprocessing`, `new_event_loop` and `run_until_complete`
returned **zero matches**, and the runtime kernel contains no threading
constructs. The assumption currently holds by construction.

**This is a maintenance obligation, not a defect.** Any future change that
introduces an `await` between task selection and claim, or that introduces
cross-thread scheduler access, **reintroduces F-13**. A regression test
should be added if that boundary is ever moved.

## 10. Conclusion

The v0.2.0 release, as tagged at `ad76180`:

- passed every mechanical gate it had — tests (266/266), lint, type check,
  QA probe (15/15), and all 16 architecture performance budgets;
- shipped with **five confirmed defects** (F-01, F-02, F-03, F-04, F-13),
  all now reproduced against the immutable tag;
- contained a **version metadata disagreement** (F-14) that no audit had
  previously identified.

Its green mechanical gates did not indicate correctness, because the suite
did not exercise the conditions that were broken.

This report reconstructs the release evidence from the immutable tag without
backdating any measurement, and without presenting post-remediation results
as original v0.2.0 results. The full remediation and verification record is
in `docs/audits/AURA-v0.2.0-final-integrity-audit.md`; the independent
concurrency review is in `docs/audits/AURA-v0.2.1-release-candidate-review.md`;
the v0.2.1 evidence checklist is in
`docs/audits/AURA-v0.2.1-release-evidence-checklist.md`.

---

*End of v0.2.0 release evidence report.*
