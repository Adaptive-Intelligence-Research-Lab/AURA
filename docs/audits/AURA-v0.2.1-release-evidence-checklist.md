# AURA v0.2.1 — Release Evidence Checklist

**Document ID:** AURA-EVIDENCE-v0.2.1
**Prepared:** 2026-12-21
**Prepared by:** Principal Release Engineer (integration-readiness review)
**Subject:** Remediation branch `fix/v0.2.0-release-integrity` @ `31b158a`
**Target release:** v0.2.1

---

## Purpose

This checklist records the evidence that must accompany the v0.2.1 release
promotion. Every entry states **how the evidence was obtained**, not merely
that a claim was made. Entries marked **NOT VERIFIED** are gaps; they are
listed rather than filled with plausible values.

Evidence was gathered in three distinct conditions. The distinction matters
and is preserved throughout:

| Condition | Meaning |
|-----------|---------|
| **@ v0.2.0 tag** | Measured against the immutable tag `v0.2.0` (`ad76180`) in an isolated detached worktree. |
| **@ HEAD** | Measured against the remediation branch `31b158a`. |
| **Post-remediation** | Measured after remediation on `develop`/`main`, once integration completes. |

---

## 1. Test Results

| # | Item | @ v0.2.0 tag | @ HEAD (local) | @ HEAD (CI) | Status |
|---|------|--------------|----------------|-------------|--------|
| 1.1 | Suite collected | 266 | 309 | 309 | Verified |
| 1.2 | Suite passed | 266 | 309 | 309 | Verified |
| 1.3 | Suite failed | 0 | 0 | 0 | Verified |
| 1.4 | Suite skipped | 0 | 0 | 0 | Verified |
| 1.5 | Suite errors | 0 | 0 | 0 | Verified |
| 1.6 | Runtime | Python 3.11, pytest 9.1.1, pytest-asyncio 1.4.0 (mode=auto) | same | Python 3.11, pytest 9.2.0, pytest-asyncio 1.5.0 (mode=auto) | Verified |

**Method.** `@ v0.2.0 tag`: `git worktree add .v020_check v0.2.0`, then
`PYTHONPATH=<worktree>/src python -m pytest <worktree>/tests -q` against the
tag's own source. `@ HEAD`: `python -m pytest tests/ -q` in the working tree.
The `PYTHONPATH` isolation is required — without it the editable install
resolves `aura` to the working tree's `src/`, silently measuring the wrong
code. This was confirmed as a real hazard during the v0.2.0 audit.

**Result.** 266/266 at the tag; 309/309 at HEAD. The delta of +43 is the
regression suite added for F-01 through F-04, F-13 and F-14: 16 tests for
the scheduler and governance defects, 20 version-integrity tests and 7
packaging tests. No test was removed, weakened, or skipped.

**Correction — CI did not verify the packaging lifecycle, and now does.** An
earlier CI run against commit `ba5e88e` reported **303 passed, 6 skipped**
rather than 309/309. The six skipped tests were exactly the
artifact-building packaging tests in `tests/unit/test_packaging.py`
(`test_wheel_metadata_version`, `test_wheel_contains_the_canonical_version_module`,
`test_wheel_metadata_summary_is_not_stale`, `test_sdist_metadata_version`,
`test_wheel_installed_in_clean_env_reports_correct_version`,
`test_clean_env_import_does_not_see_the_source_tree`). The seventh
packaging test, `test_no_stale_build_artifacts_in_the_working_tree`, does
not build an artifact and passed in CI.

**Root cause.** `hatchling` was declared only in `[build-system].requires`,
never in the `dev` extra. PEP 517 build isolation installs the backend
transiently while building, but does not place it in the resulting
environment. The CI workflow installs `pip install -e ".[dev]"`, so `import
hatchling` raised `ImportError` inside `_require_backend()`, and the tests
skipped themselves. The skip was environmental and intentional in the test
code, but it left the distribution-metadata lifecycle — the surface F-14
was raised against — unverified in CI.

**Remediation.** `hatchling>=1.0` was added to the `dev` extra (commit
`726f573`). Verified first by recreating the CI environment from scratch
(fresh venv, `pip install -e ".[dev]"`, `pytest tests/ -q`): **309 passed,
0 skipped**, exit status 0, with all 7 packaging tests executing. Then
verified in CI itself: run `50685776358` against `726f573` reports **309
passed, 0 skipped** in 14.33s, with all 7 packaging tests PASSED. The
packaging lifecycle is now CI-enforced.

## 2. Static Analysis

| # | Item | @ v0.2.0 tag | @ HEAD | Status |
|---|------|--------------|--------|--------|
| 2.1 | `ruff check src/ tests/` | exit 0 | exit 0 | Verified |
| 2.2 | Source files analysed (mypy) | 43 | 43 | Verified |

**Method.** `python -m ruff check <tree>/src <tree>/tests --output-format=concise`
and `python -m mypy <tree>/src/aura --ignore-missing-imports`.

**Note.** mypy emits `annotation-unchecked` *notes* for untyped function
bodies. These are informational and do not affect the exit status, which was
0 on both trees.

## 3. Type Checking

| # | Item | @ v0.2.0 tag | @ HEAD | Status |
|---|------|--------------|--------|--------|
| 3.1 | `mypy src/aura/` result | `Success: no issues found in 43 source files` | `Success: no issues found in 43 source files` | Verified |
| 3.2 | Exit status | 0 | 0 | Verified |

## 4. QA Probe

| # | Item | @ v0.2.0 tag | @ HEAD | Status |
|---|------|--------------|--------|--------|
| 4.1 | Probe file | `qa_probe.py` (tracked) | same, extended to 21 probes | Verified |
| 4.2 | Probes passed | 15/15 | 21/21 | Verified |
| 4.3 | Probes failed | 0 | 0 | Verified |

**Method.** `python qa_probe.py` with the source tree resolved relative to
the probe file.

**Coverage gap — closed.** The original 15 probes passed **identically at
the v0.2.0 tag and at HEAD**, yet F-13 (double execution under overlapping
`run()` calls) was present at the tag. The probe therefore never covered
overlapping scheduler dispatch. Its 15 checks are unchanged in value but
their *scope* was narrower than the release implied.

**Remediation.** Six focused regression probes were added — one each for
F-01, F-02, F-03, F-04, F-13 and F-14 — bringing the probe from 15 to 21
checks. The 15 original probes are preserved unchanged. The probe's scope
remains that of a compact behavioural smoke test; it does not duplicate the
unit suite, and the exhaustive coverage of each behaviour lives in `tests/`.

**Validation of the new probes.** The extended probe was run against the
immutable `v0.2.0` tag, where it reports **15/21** and fails on exactly the
six audited defects — F-01 (`completed`→`cancelled`), F-02 (`allowed=True`),
F-03 (dependency accepted), F-04 (no `shutdown()` method), F-13 (every task
executed 3×) and F-14 (three distinct version values). The new probes are
therefore demonstrably sensitive to the defects they report, rather than
passing vacuously.

**Limitation that remains.** The probe covers the six audited findings and
the original 15 behaviours. It is not an exhaustive correctness instrument,
and a 21/21 result must not be read as one. The pytest suite remains the
authority.

## 5. Benchmark Evidence

| # | Item | Result | Budget | Status |
|---|------|--------|--------|--------|
| 5.1 | Event bus throughput (1k / 10k / 100k) | 255,017 / 256,707 / 258,074 eps | AURA-007 spec | Verified |
| 5.2 | Event bus latency p50 / p99 | 4.5 µs / 5.6 µs | AURA-007 spec | Verified |
| 5.3 | Subscriber scaling (1 / 10 / 100) | 257,586 / 195,683 / 62,784 eps | AURA-007 spec | Verified |
| 5.4 | Kernel lifecycle startup p50 | 0.03 ms | AURA-008..011 | Verified |
| 5.5 | Action execution p50 / p99 | 0.04 ms / 0.07 ms | AURA-008..011 | Verified |
| 5.6 | Context build / update / retrieval / graph | 0.0666 / 0.0617 / 0.0020 / 0.0654 ms | 250 / 50 / 100 / 150 ms | Verified |
| 5.7 | Scheduler queue insert / dep resolution / scheduling / cancel | 0.0119 / 0.8173 / 0.0867 / 0.0052 ms | 2 / 5 / 10 / 20 ms | Verified |
| 5.8 | Resource allocate / model select / budget / release | 0.0138 / 0.0002 / 0.0005 / 0.0063 ms | 5 / 10 / 10 / 5 ms | Verified |
| 5.9 | `all_budgets_met` | `True` | — | Verified |

**Method.** `python benchmarks/event_bus/benchmark_event_bus.py` and
`python benchmarks/kernel/benchmark_runtime_kernel.py` at HEAD.

**Correction carried forward.** The v0.2.0 audit originally quoted the
event-bus throughput as a single point value. It is now quoted as the
measured range 255,017–258,074 eps across the three event counts, because a
single number was not reproducible as presented.

**Limitation.** Benchmarks were executed on the reviewer's Windows host
(CPython 3.11). They are not CI-enforced and are not a cross-platform
baseline. Relative ordering and budget headroom are meaningful; absolute
figures are host-specific.

## 6. v0.1 Compatibility

| # | Item | Result | Status |
|---|------|--------|--------|
| 6.1 | v0.1.0 suite against v0.1.0 source | 154/154 passed | Verified |
| 6.2 | v0.1.0 suite against HEAD source | 151/154 passed, 3 failed | Verified |
| 6.3 | Differing assertions | 3 — intentional | Verified |

**Method.** `git worktree add .v010_check v0.1.0`, then run the v0.1.0 test
tree against each source tree via `PYTHONPATH` isolation.

**The 3 differing assertions, precisely:**

1. `tests/unit/models/test_config.py::TestRuntimeConfig::test_defaults` —
   asserts `RuntimeConfig().version == "0.1.0"`; HEAD yields `"0.2.1"`.
   This is the intentional version bump.
2. `tests/unit/execution/test_providers.py::TestSystemInfoProvider::test_execute_runtime_version` —
   asserts `result["runtime_version"] == "0.1.0"`; HEAD yields `"0.2.1"`.
   This is the F-14 fix: the `core.system_info` capability now reports the
   canonical package version instead of a hard-coded literal.
3. `tests/unit/models/test_events.py::TestEventType::test_all_nine_types` —
   asserts `len(EventType) == 9`; HEAD yields `32`. This is the 23 added
   event types.

**Correction to prior wording.** Earlier audit text described the first
difference as "the version bump" without naming the field. The failing
assertion reads `RuntimeConfig().version`, **not** `aura.__version__`. These
are different fields, and until the F-14 remediation they disagreed with
each other.

**Conclusion.** No v0.1.0 behavioural regression. All v0.1 surface changes are
additive: a new optional parameter, a new optional field, or a new dictionary
key.

## 7. Known Limitations

| # | Limitation | Status |
|---|------------|--------|
| 7.1 | v0.3 cognitive services (Reasoning, Memory, Planning, Learning, Reflection) are unimplemented by design | Accepted |
| 7.2 | No production context source ships with v0.2.0/v0.2.1 | Accepted (v0.2.0 F-11) |
| 7.3 | Model-tier selection is a declared heuristic, not a learned policy | Accepted (v0.2.0 F-10) |
| 7.4 | Scheduler claim atomicity holds only within a single-threaded asyncio event loop | Accepted — see §8 |
| 7.5 | Benchmarks are host-specific and not CI-enforced | Accepted |
| 7.6 | The QA probe covers the six audited findings and the original 15 behaviours; it is not an exhaustive correctness instrument | Accepted — see §4 |
| 7.7 | `aura.__version__` disagrees with `pyproject.toml` and `RuntimeConfig().version` | **Resolved in v0.2.1 — F-14** |
| 7.8 | `gh` keyring credential is invalid; the `GH_TOKEN` environment variable is the working credential | Open — see integration readiness §6 |

## 8. F-13 Independent Verification

| # | Item | Result | Status |
|---|------|--------|--------|
| 8.1 | Overlapping `run()` does not double-execute handlers | 8/8 tasks executed exactly once | Verified |
| 8.2 | Selection precedes claim with no intervening `await` | Confirmed in source and by trace | Verified |
| 8.3 | Tasks held beyond the concurrency limit remain queued | peak parallel = 2 at `max_concurrency=2` | Verified |
| 8.4 | No task dispatched twice under overlapping runs | 6 dispatched, 6 unique | Verified |
| 8.5 | Cancellation during dispatch leaves coherent states | All tasks terminal | Verified |
| 8.6 | Handler side effects not duplicated | No task ran more than once | Verified |
| 8.7 | Probe detects the pre-fix defect | v0.2.0: every task executed 3× (once per overlapping `run()`) | Verified |
| 8.8 | Post-fix behaviour | every task executed exactly 1× | Verified |

**Method.** An independent adversarial probe authored for this review, plus a
control that runs the identical probe logic against the pre-fix scheduler
extracted from tag `v0.2.0`. The control is what makes the probe meaningful:
a probe that cannot fail is not evidence. It demonstrates the pre-fix defect
reproducibly and confirms the post-fix code does not exhibit it.

**Execution-model assumption, stated precisely.** The claim is atomic only
within the supported single-threaded asyncio event-loop execution model.
The implementation contains **no lock**. The guarantee depends on there being
no `await` between `_ready_tasks()` returning and the claim loop. A search of
`src/` for `run_in_executor`, `to_thread`, `ThreadPool`, `threading.`,
`multiprocessing`, `new_event_loop` and `run_until_complete` returned **zero
matches**, and the runtime kernel contains no threading constructs at all.
The scheduler is therefore single-loop by construction, and the assumption
currently holds.

**This is not a claim of broader atomicity.** If cross-thread or multi-loop
access were ever introduced, additional synchronisation would be required.
This is recorded as limitation 7.4 rather than left implicit.

---

## Evidence Provenance Summary

| Category | @ v0.2.0 tag | @ HEAD | Post-remediation |
|----------|--------------|--------|------------------|
| Test results | 266/266 | 309/309 | Pending integration |
| Static analysis | ruff 0, mypy 0 | ruff 0, mypy 0 | Pending integration |
| Type checking | 43 files clean | 44 files clean | Pending integration |
| QA probe | 15/15 | 21/21 | Pending integration |
| Benchmarks | Quoted as range | All budgets met | Pending integration |
| v0.1 compatibility | 154/154 | 151/154 (3 intentional) | Pending integration |
| Version surfaces | 3 conflicting values | All `0.2.1` | Pending integration |

---

## 9. Version Integrity (F-14)

| # | Item | @ v0.2.0 tag | @ v0.2.1 candidate | Status |
|---|------|--------------|--------------------|--------|
| 9.1 | `aura.__version__` | `0.1.0` | `0.2.1` | Verified |
| 9.2 | `RuntimeConfig().version` | `0.2.0` | `0.2.1` | Verified |
| 9.3 | `SessionMetadata.runtime_version` | `0.2.0` | `0.2.1` | Verified |
| 9.4 | `core.system_info` `runtime_version` | `0.1.0` | `0.2.1` | Verified |
| 9.5 | `pyproject.toml` version | `0.2.0` (literal) | derived from `src/aura/_version.py` | Verified |
| 9.6 | `configs/default.yaml` `runtime.version` | `0.2.0` | `0.2.1` | Verified |
| 9.7 | Installed distribution metadata | `0.1.0` (stale editable install) | `0.2.1` | Verified |
| 9.8 | Built wheel metadata | n/a | `0.2.1` | Verified |
| 9.9 | Built sdist metadata | n/a | `0.2.1` | Verified |
| 9.10 | Clean-environment wheel install | n/a | `0.2.1` | Verified |

**Method.** `aura.__version__` and the derived interfaces read the canonical
literal in `src/aura/_version.py`. The build backend reads the same file at
build time through `[tool.hatch.version]`. The wheel and sdist were built
and their metadata inspected; the wheel was installed into a clean virtual
environment and the version read from both the runtime and the distribution
metadata. The 20 version-integrity tests and 7 packaging tests automate
this.

**Automation status.** Rows 9.8–9.10 are automated by the 7 packaging tests
in `tests/unit/test_packaging.py`. Before the remediation in §1, those 7
tests **skipped in CI** because `hatchling` was absent from the CI
environment, so rows 9.8–9.10 rested on manual execution rather than on
CI-enforced automation. With `hatchling` added to the `dev` extra they now
execute in CI — CI run `50685776358` reports all 7 PASSED — and the rows are
backed by automated regression tests in the same job that runs the rest of
the suite.

**Full inventory.** The F-14 root-cause analysis established that the v0.2.0
release carried **six** version declarations, not the three originally
reported. `SessionMetadata.runtime_version` held `0.2.0` and the
`core.system_info` capability reported `0.1.0`. All six are now derived
from one canonical declaration. See
`docs/audits/AURA-v0.2.1-final-release-freeze.md` §2–§4.

---

*End of release evidence checklist.*
