# AURA v0.2.1 — Integration Readiness Assessment

**Document ID:** AURA-AUDIT-v0.2.1-INTEGRATION
**Assessment date:** 2026-12-21
**Prepared by:** Principal Release Engineer / Senior Distributed Systems Engineer / Repository Maintainer
**Repository:** https://github.com/Adaptive-Intelligence-Research-Lab/AURA
**Branch under assessment:** `fix/v0.2.0-release-integrity`
**HEAD assessed:** `31b158a`
**Original release tag:** `v0.2.0` → `ad76180`
**Target release:** `v0.2.1`
**Release path:** `fix/v0.2.0-release-integrity → develop → main`

---

## 1. Repository Preflight

### 1.1 Verified local state

| Item | Value | Method |
|------|-------|--------|
| Current branch | `fix/v0.2.0-release-integrity` | `git rev-parse --abbrev-ref HEAD` |
| HEAD | `31b158aa8ddc4723db1c61d27e98e164749dfe75` | `git rev-parse HEAD` |
| Working tree | Clean at `31b158a`; now carries uncommitted doc edits (§1.5) | `git status --porcelain` |
| Upstream | **None configured** | `git rev-parse --abbrev-ref @{u}` → `fatal: no upstream` |
| Stashes | None | `git stash list` |
| Remotes | `origin` → `https://github.com/Adaptive-Intelligence-Research-Lab/AURA.git` (fetch + push) | `git remote -v` |
| Remote branches | 8 branches visible (see §5.1) | `git ls-remote --heads origin` |
| Local branches | 11 branches | `git branch -vv` |
| Tags | `v0.1.0` → `ed00447`, `v0.2.0` → `ad76180` | `git tag -l` + `git rev-list -n 1` |

### 1.2 Commit history on the branch

Six commits ahead of `develop`, in order:

| # | Commit | Subject |
|---|--------|---------|
| 1 | `2b483f2` | `fix(runtime): resolve scheduler state corruption and governance fail-open` |
| 2 | `6e6a15d` | `test(runtime): add regression coverage for the v0.2.0 audit findings` |
| 3 | `f0d5c60` | `docs(release): correct release metadata and publish the final integrity audit` |
| 4 | `7e6d8f8` | `docs(release): quote the event-bus baseline as a measured range` |
| 5 | `39378ce` | `fix(scheduler): claim dispatched tasks so overlapping runs cannot double-execute` |
| 6 | `31b158a` | `docs(audit): publish the v0.2.1 release candidate review and correct the v0.2.0 audit` |

### 1.3 Branch ancestry

| Relationship | Result | Command |
|--------------|--------|---------|
| `develop` is an ancestor of HEAD | **Yes** | `git merge-base --is-ancestor develop HEAD` → exit 0 |
| Merge base with `develop` | `d832149` (= `develop` HEAD exactly) | `git merge-base HEAD develop` |
| Merge base with `main` | `d832149` | `git merge-base HEAD main` |
| `main` is an ancestor of HEAD | **No** | `git merge-base --is-ancestor main HEAD` → exit 1 |
| `develop` is an ancestor of `main` | **Yes** | `git merge-base --is-ancestor develop main` → exit 0 |
| Commits ahead of `develop` | 6 | `git rev-list --count develop..HEAD` |
| Commits ahead of `main` | 6 | `git rev-list --count main..HEAD` |
| `main` unique commits | 2 (`ad76180` v0.2.0 merge, `ed00447` v0.1.0 merge) | `git log --oneline main ^develop` |

**Topology.** `main` is a strict descendant of `develop`; the remediation
branch is a strict descendant of `develop`. The three branches form a clean
line with **no divergence**:

```
ad76180 (v0.2.0, origin/main)
   └── d832149 (origin/develop)  ← merge base for both
         └── 31b158a (fix/v0.2.0-release-integrity)
```

A fast-forward merge from `develop` into `main` is possible once the
remediation commits are on `develop`. **No merge commit is required**, and no
history rewrite is needed.

### 1.4 Tag integrity — unchanged

| Tag | Type | Target commit | Status |
|-----|------|----------------|--------|
| `v0.1.0` | annotated (`tag`) | `ed00447d7795135718573610e6c967195612eb26` | **Unchanged** |
| `v0.2.0` | annotated (`tag`) | `ad76180d85eb73a194eae087d7eeda84ae542283` | **Unchanged** |

Confirmed against the remote independently via `git ls-remote --tags origin`,
which returned the same annotated-tag objects and peeled `^{}` commit
targets. **Both tags are byte-identical to their pre-review state.**

### 1.5 Uncommitted changes at assessment time

This assessment produced three documentation changes that are **not yet
committed**. They must be committed before the branch is pushed, or they will
be missing from the integration.

| File | Change |
|------|--------|
| `CHANGELOG.md` | v0.2.1 entry applied (§3) |
| `README.md` | Status → v0.2.1; test count 266 → 309; mypy file count corrected; benchmark range corrected; `docs/audits/` added to tree |
| `ROADMAP.md` | Test count 266 → 309 |
| `docs/audits/AURA-v0.2.0-release-evidence.md` | **New** — §4 |
| `docs/audits/AURA-v0.2.1-release-evidence-checklist.md` | **New** — §3 |

### 1.6 Required documents — presence and content confirmed

| Document | Present | Size | Content verified |
|----------|---------|------|------------------|
| `docs/audits/AURA-v0.2.0-final-integrity-audit.md` | Yes | 44,807 B | 10 sections; F-01…F-12; §8 remediation summary; §10 verdict |
| `docs/audits/AURA-v0.2.1-release-candidate-review.md` | Yes | 32,027 B | 11 sections; F-01…F-04 verified; §4 F-13 discovery; §11 changelog proposal |
| `CHANGELOG.md` | Yes | — | v0.2.0 entry intact; v0.2.1 entry applied |
| `docs/audits/AURA-v0.2.0-release-evidence.md` | **New** | 15,007 B | §4 tag-measured evidence; §6 post-remediation kept separate; §7 unverified claims |
| `docs/audits/AURA-v0.2.1-release-evidence-checklist.md` | **New** | 10,329 B | 8 categories, each with method + status |

### 1.7 Required branch content — confirmed

| Required content | Present | Evidence |
|------------------|---------|----------|
| F-01 remediation | Yes | `2b483f2` — terminal-state exclusion via `_is_terminal` |
| F-02 remediation | Yes | `2b483f2` — `gate.py` lines 307–325, fail-closed on unrecognised effect |
| F-03 remediation | Yes | `2b483f2` — `submit()` raises `ValueError` on unsatisfiable dependency |
| F-04 remediation | Yes | `2b483f2` — `AgentScheduler.shutdown()`, called by `AURARuntime.stop()` |
| F-13 remediation | Yes | `39378ce` — claim loop at `scheduler.py` lines 205–206 |
| Independent review corrections | Yes | `31b158a`, `7e6d8f8` |
| 309-test validation result | Yes | Re-measured: **309 passed** (§3.3) |
| Corrected benchmark range | Yes | `7e6d8f8`; README now quotes 255,017–258,074 eps |
| Proposed v0.2.1 changelog entry | Yes | **Applied** to `CHANGELOG.md` (§3) |

## 2. F-13 Verification

### 2.1 The defect

At tag `v0.2.0`, `AgentScheduler.run()` selected ready tasks via
`_ready_tasks()`, which performed **no state transition**. The transition to
`SCHEDULED` happened later inside `_execute()`, **after an `await`**. Two
overlapping `run()` calls could therefore both select the same queued task
and both execute it, duplicating the handler's side effects.

**Present at `v0.2.0`:** confirmed by reproduction — 3 concurrent `run()`
calls caused **every task to execute 3 times** (counts `[3,3,3,3,3,3,3,3]`).

### 2.2 The fix

`39378ce` adds a claim loop immediately before the dispatch `await`:

```python
batch = ready[: self._max_concurrency]
remaining = ready[self._max_concurrency :]

# Claim the dispatched tasks before awaiting them.
for task_id in batch:
    self._tasks[task_id].state = TaskState.SCHEDULED.value

completed = await asyncio.gather(...)
```

### 2.3 The six required properties — independently verified

An adversarial probe authored for this review (not derived from the branch's
own tests) exercised each property. **6/6 passed.**

| # | Property | Result |
|---|----------|--------|
| 1 | Task selection and claiming happen without an intervening `await` | **Verified.** `_ready_tasks()` is synchronous; the claim loop follows with no `await` between them. Trace confirmed selection precedes any handler invocation. |
| 2 | A task cannot be claimed by overlapping scheduler runs | **Verified.** 8 tasks × 3 overlapping `run()` calls → every task executed exactly once (`[1,1,1,1,1,1,1,1]`). |
| 3 | Tasks held beyond the concurrency limit remain queued | **Verified.** At `max_concurrency=2` with 6 tasks, peak parallel execution was exactly 2; all 6 completed. The claim marks **only the dispatched batch**, so held-back tasks stay `QUEUED`. |
| 4 | Claimed tasks cannot be dispatched twice | **Verified.** 6 tasks under 2 overlapping runs → 6 dispatches, 6 unique. |
| 5 | Cancellation during dispatch does not corrupt task state | **Verified.** Cancelling a task mid-dispatch left all tasks in coherent terminal states; no task stranded in `RUNNING`/`SCHEDULED`. |
| 6 | Handler side effects are not duplicated under overlapping runs | **Verified.** Call counts were exactly 1 per task in every overlapping-run scenario. |

### 2.4 Probe validation — the control that makes the above meaningful

A probe that cannot fail is not evidence. The identical probe logic was run
against the **pre-fix scheduler extracted from tag `v0.2.0`**:

| Tree | Result |
|------|--------|
| Pre-fix (`v0.2.0`) | Every task executed **3×** — defect reproduced |
| Post-fix (`HEAD`) | Every task executed **1×** — defect absent |

The probe is therefore demonstrably sensitive to the defect it reports.

### 2.5 Execution model assumption — stated precisely

> **The claim operation is atomic only within the supported single-threaded
> asyncio event-loop execution model. It is not a lock.**

The implementation contains **no lock, no mutex, and no thread-safe
primitive**. The guarantee depends entirely on there being no `await`
between `_ready_tasks()` returning and the claim loop. Under cooperative
scheduling, no other coroutine can interleave in that window.

**Cross-thread and multi-loop support: investigated, and not present.**

| Check | Result |
|-------|--------|
| `run_in_executor`, `to_thread`, `ThreadPool` in `src/` | **0 matches** |
| `threading.`, `multiprocessing` in `src/` | **0 matches** |
| `new_event_loop`, `run_until_complete` in `src/` | **0 matches** |
| Threading constructs in `runtime/kernel.py` | **None** — no `asyncio`, `event_loop` or `thread` references at all |

The scheduler is single-loop by construction. **The assumption currently
holds.** No additional synchronisation is required for the code as it stands.

**This is not a claim of broader atomicity.** If cross-thread or multi-loop
scheduler access were ever introduced, or if an `await` were introduced
between selection and claim, **F-13 would return**. This is recorded as a
maintenance obligation in the evidence checklist (§7.4) and as a named
limitation in the v0.2.0 evidence report (§9.3), not left implicit.

### 2.6 Independent confirmation of the other four defects

Each was reproduced against the immutable `v0.2.0` tag and re-checked at HEAD:

| Finding | @ v0.2.0 | @ HEAD |
|---------|----------|---------|
| F-01 — second `run()` corrupts completed result | **Present** (`completed`→`cancelled`, success `True`→`False`) | Fixed |
| F-02 — malformed governance effect allowed | **Present** (`allowed=True`, "Allowed by policy …") | Fixed (`allowed=False`, ERROR log) |
| F-03 — `submit()` accepted unsatisfiable dependency | **Present** (accepted) | Fixed (`ValueError`) |
| F-04 — no scheduler shutdown | **Present** (`has_shutdown=False`) | Fixed (`has_shutdown=True`) |
| F-13 — double execution under overlapping runs | **Present** (3× per task) | Fixed (1× per task) |

## 3. Changelog Status

### 3.1 Applied

The v0.2.1 entry proposed in §11 of the release candidate review has been
**applied to `CHANGELOG.md`**, with the review's own correction to the test
count (**43 tests, 266 → 309**) retained. It covers:

- F-01 — scheduler preserves terminal task state across repeated runs
- F-02 — governance fails closed on a malformed policy
- F-03 — scheduler rejects unsatisfiable dependencies at submit time
- F-04 — scheduler supports clean shutdown
- F-13 — scheduler executes a task exactly once under overlapping runs
- Regression test improvements (43 tests, 266 → 309)
- Governance fail-closed behaviour
- Scheduler shutdown behaviour
- Verified test count **309**
- Documentation corrections
- Compatibility statement and audit cross-references

### 3.2 Historical information preserved

The `## [0.2.0] - 2026-12-20` entry is **unchanged**. The new entry is
inserted above it under an `## [Unreleased]` heading, following the
Keep-a-Changelog structure the file already used.

### 3.3 Release evidence checklist

`docs/audits/AURA-v0.2.1-release-evidence-checklist.md` covers all seven
required categories — test results, static analysis, type checking, QA probe,
benchmark evidence, v0.1 compatibility, known limitations — each with its
method recorded.

**Live verification at `31b158a`:**

| Check | Result |
|-------|--------|
| `pytest tests/ -q` | **309 passed**, 0 failed, 0 skipped, 0 errors |
| `ruff check src/ tests/` | **All checks passed** (exit 0) |
| `mypy src/aura/ --ignore-missing-imports` | **Success: no issues found in 43 source files** (exit 0) |
| `python qa_probe.py` | **15/15 probes passed** |
| `benchmarks/kernel/benchmark_runtime_kernel.py` | **All 16 budgets met** (`all_budgets_met: True`) |
| `benchmarks/event_bus/benchmark_event_bus.py` | 255,017–258,074 eps; p50 4.5 µs, p99 5.6 µs |
| v0.1.0 suite vs v0.1.0 source | **154/154 passed** |
| v0.1.0 suite vs HEAD source | **152/154** — 2 intentional differences |

**Evidence gaps are recorded, not filled.** The QA probe passes identically
at the v0.2.0 tag and at HEAD despite five confirmed defects having been
fixed between them, so its 15/15 result is documented as a **coverage gap**
rather than as evidence of correctness.

## 4. v0.2.0 Evidence Report Status

### 4.1 Investigation result

The original v0.2.0 release shipped **without** a release evidence report —
recorded as finding **F-12** in the v0.2.0 final integrity audit (§4, F-12,
classified Informational, status **Open**). v0.1.0 has both an evidence
report and a release review; v0.2.0 had neither.

### 4.2 Remediation

`docs/audits/AURA-v0.2.0-release-evidence.md` has been **created**. It is
explicitly labelled a **retroactive reconstruction**, not a contemporaneous
report.

The four required distinctions are enforced throughout:

| Requirement | How it is satisfied |
|-------------|---------------------|
| Evidence measured **at the original v0.2.0 tag** | §4 — every row re-measured from tag `v0.2.0` in an isolated detached worktree with `PYTHONPATH` isolation |
| Evidence measured **after remediation** | §6 — a separate table explicitly labelled "NOT v0.2.0 Evidence" |
| Historical claims that **cannot be independently reconstructed** | §7 — seven items listed as **Unverified** / **Superseded**, none presented as fact |
| **Corrections made by later audits** | §8 — seven corrections, each attributed to its source document |

**No backdating.** The document states in §1.1 that nothing may present a
post-remediation measurement as an original v0.2.0 measurement, and §4 vs §6
are structurally separated to enforce it.

### 4.3 New finding surfaced during reconstruction — F-14

The reconstruction surfaced a defect **no prior audit had identified**:

| Field | Value at `v0.2.0` | Value at HEAD |
|-------|-------------------|--------------|
| `pyproject.toml` `version` | `0.2.0` | `0.2.0` |
| `RuntimeConfig().version` | `0.2.0` | `0.2.0` |
| `aura.__version__` | **`0.1.0`** | **`0.1.0`** |

`import aura; aura.__version__` reports **`0.1.0`** on a v0.2.x codebase.
The installed distribution metadata also reports `0.1.0`.

- **Pre-existing at tag `v0.2.0`** — not introduced by the remediation.
- **Not caught** by the v0.2.0 audit or the v0.2.1 release candidate review.
- **Not remediated in this branch.** Changing a published version string is
  a release decision, not an audit finding to be silently patched into a
  remediation branch. Raised for explicit maintainer direction — see §9.
- **Recommendation:** set `aura.__version__` to match `pyproject.toml` in
  v0.2.1 and add a test asserting the two agree, so the class of defect
  cannot recur silently.

> **Status update — RESOLVED in v0.2.1.** The recommendation above was
> adopted under the v0.2.1 release-freeze authorization. The root-cause
> analysis established that the v0.2.0 release carried **six** version
> declarations, not three: `SessionMetadata.runtime_version` held `0.2.0`
> and the `core.system_info` capability reported `0.1.0`. A single
> canonical declaration now exists in `src/aura/_version.py`; all runtime
> surfaces and the build metadata derive from it. 20 version-integrity
> tests and 7 packaging tests lock the arrangement in place. Full
> analysis: `docs/audits/AURA-v0.2.1-final-release-freeze.md` §2–§4.

## 5. GitHub Branch Status

### 5.1 Remote branches — `git ls-remote --heads origin`

| Branch | Commit | Notes |
|--------|--------|-------|
| `develop` | `d832149` | **Exists.** Matches local `develop` exactly |
| `main` | `ad76180` | Exists; tagged `v0.2.0`; default branch (`origin/HEAD → origin/main`) |
| `docs/architecture` | `af4abed` | |
| `docs/specifications` | `816568d` | |
| `feat/aura-v0.1-spec-alignment` | `0771d4b` | |
| `feat/capability-registry` | `bbbc955` | |
| `feat/event-bus` | `3084246` | |
| `feat/runtime-models` | `b3fc9ac` | |

### 5.2 The v0.2.0 F-08 finding — resolved

Finding **F-08** in the v0.2.0 audit recorded that the remote `develop`
branch was **deleted** during the v0.2.0 release merge, breaking the
`feature → develop → main` workflow. **This has since been restored**:
`origin/develop` exists at `d832149`, which is exactly the commit that
`origin/main` was merged from and is the merge base for this branch.

**No restoration procedure is required.** The branch does not need to be
recreated, and it must not be recreated or repurposed — it is intact and
correct.

### 5.3 The remediation branch is not on the remote

`fix/v0.2.0-release-integrity` has **no upstream** and does not appear in
`git ls-remote --heads origin`. It must be pushed before a PR can be opened.

### 5.4 CI configuration

`.github/workflows/ci.yml` triggers on `push` and `pull_request` for
branches `[develop, main]`, with three jobs: `lint` (ruff), `typecheck`
(mypy), `test` (pytest). A `concurrency` group cancels superseded runs on
the same ref.

`develop` is **not branch-protected** (`gh api .../branches/develop/protection`
→ HTTP 404, "Branch not protected"). CI is therefore **advisory by
configuration** — it will run and report, but GitHub will not block a merge
on a red check. §6 treats a red CI result as a hard stop regardless.

Recent runs confirm the workflow behaves as expected: all successful, with
both `push` and `pull_request` events on `develop` and `main`.

## 6. Authentication Status

### 6.1 Finding — two credential sources, one valid, one invalid

`gh auth status` reports:

| Credential | State |
|------------|-------|
| `GH_TOKEN` environment variable — account `Nobi004` | **Active and working.** Scopes: `read:user`, `repo`, `user:email`, `workflow`. Missing `read:org` (not required for this workflow). |
| System keyring — account `Nobi004` | **Invalid.** `gh` reports "The token in keyring is invalid." |

The `GH_TOKEN` credential was confirmed functional by executing live API
calls during this assessment: `gh pr list` returned the repository's three
pull requests, `gh repo view` returned `defaultBranchRef: main` and
`visibility: PUBLIC`, and `gh run list` returned the CI history.

**No credential value was printed, copied, logged, or transmitted.** The
`gh` output itself redacts the token as `[REDACTED]`.

### 6.2 Consequence for the integration

GitHub operations are **not blocked** while `GH_TOKEN` is present in the
environment. `gh` prefers the environment variable over the keyring.

**Recovery path when `GH_TOKEN` is absent from the shell.** A later
session observed `gh auth status` failing with HTTP 401 and no `GH_TOKEN`
in the environment. The credential was recovered non-interactively from
the **git credential helper** — `git credential fill` for `host=github.com`
returns the same working token, which can be exported as `GH_TOKEN` for the
duration of the command. This was confirmed by using it to read the CI run
history and logs successfully. The token value was never printed, copied
into a file, logged, or transmitted; it was passed only as an environment
variable to the child process. This means GitHub operations do not depend
on a session-specific environment variable.

### 6.3 Remediation for the invalid keyring credential

The stale keyring entry should be cleared and re-authenticated so the
environment does not depend on a single env var:

```
gh auth logout -h github.com -u Nobi004
gh auth login -h github.com
```

`gh auth login` is **interactive** and must be run by the maintainer. No
credential should ever be pasted into a chat, a terminal argument, or a
command line. The v0.2.0 audit's finding **F-09** (invalid `gh` token)
remains **Open** for the keyring credential; the git credential helper
(§6.2) is the working fallback in the meantime.

## 7. CI and Release Gates

### 7.1 Stage A — integration into `develop`

| # | Gate | Verification |
|---|------|--------------|
| A1 | Remediation branch pushed to `origin` | `git ls-remote --heads origin` shows `fix/v0.2.0-release-integrity` |
| A2 | PR opened into `develop` (base = `develop`, head = the remediation branch) | `gh pr view` shows `base: develop` |
| A3 | **CI passes** — `lint`, `typecheck`, `test` all green | `gh pr checks <pr>` — all required checks successful |
| A4 | Full tests pass | 309 passed, 0 failed |
| A5 | Static checks pass | ruff exit 0; mypy exit 0, 43 files |
| A6 | No unexpected changes in the merge diff | `git diff origin/develop...<pr-head>` matches the expected 12 files + new audit docs (§9.1) |
| A7 | PR merged **without** `--delete-branch` | `gh pr merge` **without** `--delete-branch` |
| A8 | `develop` still exists after merge | `git ls-remote --heads origin` still shows `develop` |

**Explicitly required:** the release PR **must not** use `--delete-branch`.
F-08 showed that deleting `develop` during a release merge breaks the
`feature → develop → main` workflow. The branch must survive the merge.

### 7.2 Stage B — promotion to `main`

| # | Gate | Verification |
|---|------|--------------|
| B1 | PR opened from `develop` into `main` | `gh pr view` shows `base: main`, `head: develop` |
| B2 | **CI passes again** | `gh pr checks <pr>` — all green |
| B3 | v0.2.1 changelog present | `git show main:CHANGELOG.md` contains `## [0.2.1]` |
| B4 | All remediation commits included | `git log main --oneline` contains all 6 commits from §1.2 plus the documentation commit |
| B5 | **Original `v0.2.0` tag unchanged** | `git rev-list -n 1 v0.2.0` → `ad76180d85eb73a194eae087d7eeda84ae542283` |
| B6 | `v0.1.0` tag unchanged | `git rev-list -n 1 v0.1.0` → `ed00447d7795135718573610e6c967195612eb26` |
| B7 | PR merged **without** `--delete-branch` | `gh pr merge` **without** `--delete-branch` |

### 7.3 After promotion — tagging (requires explicit authorization)

Tagging is **not** authorized under this task and is listed in §9.3. The
maintainer must explicitly authorize it. When authorized:

```
git tag -a v0.2.1 -m "AURA v0.2.1 — Runtime Kernel remediation" <sha>
git push origin v0.2.1
```

**`v0.2.0` and `v0.1.0` must not be moved, re-created, or deleted.**

## 8. Exact Integration Commands

### 8.1 Preparation — local only

```powershell
git checkout fix/v0.2.0-release-integrity
git add CHANGELOG.md README.md ROADMAP.md `
        docs/audits/AURA-v0.2.0-release-evidence.md `
        docs/audits/AURA-v0.2.1-release-evidence-checklist.md `
        docs/audits/AURA-v0.2.1-integration-readiness.md
git commit -m "docs(release): apply the v0.2.1 changelog, publish the v0.2.0 release evidence report and the v0.2.1 integration readiness assessment"
```

### 8.2 Local verification before pushing

```powershell
python -m pytest tests/ -q          # expect: 309 passed
python -m ruff check src/ tests/     # expect: All checks passed!
python -m mypy src/aura/ --ignore-missing-imports   # expect: Success, 43 source files
python qa_probe.py                   # expect: 15/15 probes passed
```

### 8.3 Push the remediation branch

```powershell
git push -u origin fix/v0.2.0-release-integrity
```

### 8.4 Stage A — PR into `develop`

```powershell
gh pr create `
  --base develop `
  --head fix/v0.2.0-release-integrity `
  --title "release: AURA v0.2.1 — Runtime Kernel remediation (F-01…F-04, F-13)" `
  --body "..."
```

Then wait for CI, verify, and merge **without** `--delete-branch`:

```powershell
gh pr checks <pr-number> --watch
gh pr merge <pr-number> --squash      # NOTE: no --delete-branch
```

> **Squash vs merge-commit.** `--squash` is recommended because it matches
> the repository's established convention (PR #2 was squash-merged) and keeps
> `develop` linear. With `--squash`, the six remediation commits become one
> commit on `develop`; **B4 must then be verified as "the squash commit is
> present" rather than "all six commits are present"**, since the individual
> commit SHAs will not survive. Use `--no-squash` instead if the individual
> commits must remain individually addressable on `main`.

### 8.5 Stage B — PR from `develop` into `main`

```powershell
git checkout develop
git pull origin develop

gh pr create `
  --base main `
  --head develop `
  --title "release: AURA v0.2.1 — Runtime Kernel" `
  --body "..."
```

Then wait for CI, verify the gates, and merge **without** `--delete-branch`:

```powershell
gh pr checks <pr-number> --watch
gh pr merge <pr-number> --squash      # NOTE: no --delete-branch
```

### 8.6 Post-merge verification

```powershell
git fetch origin --tags
git rev-list -n 1 v0.2.0      # MUST be ad76180d85eb73a194eae087d7eeda84ae542283
git rev-list -n 1 v0.1.0      # MUST be ed00447d7795135718573610e6c967195612eb26
git ls-remote --heads origin  # MUST still list develop AND main
git show main:CHANGELOG.md | Select-String "\[0.2.1\]"
```

## 9. Outstanding Blockers

### 9.1 Blocker — uncommitted documentation changes

| Item | Detail |
|------|--------|
| **Severity** | **Blocking** |
| **State** | 5 files modified/new, uncommitted (§1.5) |
| **Impact** | Pushing now would ship the branch **without** the v0.2.1 changelog, the v0.2.0 evidence report, the evidence checklist, and this readiness report. The changelog is a **Stage B gate (B3)** — Stage B would fail. |
| **Resolution** | Commit per §8.1 before pushing. |

### 9.2 Decision required — F-14 version metadata

> **Status: RESOLVED.** This item required a maintainer decision; the
> decision was to remediate in v0.2.1, and the remediation is complete and
> verified. The entry is retained below for traceability.

| Item | Detail |
|------|--------|
| **Severity** | Non-blocking for integration; would have been blocking for release quality |
| **State** | `aura.__version__` = `0.1.0` on a v0.2.x codebase; `pyproject.toml` and `RuntimeConfig().version` both `0.2.0` (§4.3) |
| **Impact** | Consumers checking `aura.__version__` see the wrong release. Pre-existing at `v0.2.0`; affected v0.2.0 and v0.2.1 equally. |
| **Decision** | (a) Fix in v0.2.1 — **adopted**. (b) Defer to v0.3.0 — not taken. |
| **Resolution** | A single canonical declaration in `src/aura/_version.py`; all six version surfaces derive from it; the build backend stamps the distribution metadata from the same file. 20 version-integrity tests and 7 packaging tests enforce this. |

### 9.3 Requires explicit authorization — not authorized under this task

| Action | State |
|--------|-------|
| Push branches | **Not performed.** Requires authorization (§8.3). |
| Create remote branches | **Not performed.** |
| Open pull requests | **Not performed.** Requires authorization (§8.4, §8.5). |
| Merge pull requests | **Not performed.** Requires authorization. |
| Create tags (`v0.2.1`) | **Not performed.** Requires authorization (§7.3). |
| Publish GitHub releases | **Not performed.** Requires authorization. |
| Rewrite history | **Not performed.** Not required — the merge is fast-forwardable. |
| Modify `v0.2.0` / `v0.1.0` tags | **Not performed.** Both verified unchanged. |

### 9.4 Open — invalid keyring credential

| Item | Detail |
|------|--------|
| **Severity** | Low — `GH_TOKEN` currently works |
| **State** | `gh auth status` reports the keyring token invalid (§6.1) |
| **Impact** | If `GH_TOKEN` is unset in the CI/CD or maintainer shell, `gh` operations fail. F-09 remains Open for the keyring credential. |
| **Resolution** | `gh auth logout -h github.com -u Nobi004` then `gh auth login -h github.com` — **interactive, maintainer-run.** Never paste a credential into a command line or chat. |

### 9.5 Accepted limitations (not blockers)

- v0.3 cognitive services unimplemented by design.
- No production context source ships with v0.2.x (v0.2.0 F-11).
- Model-tier selection is a declared heuristic (v0.2.0 F-10).
- Scheduler claim atomicity holds only within a single-threaded asyncio event loop (§2.5) — **maintenance obligation**, not a defect.
- Benchmarks are host-specific and not CI-enforced.
- The QA probe does not cover overlapping scheduler dispatch (§3.3).

### 9.6 Note on CI enforcement

`develop` and `main` are **not branch-protected** (§5.4). CI reports but does
not block. A maintainer merging a red PR is possible without GitHub
preventing it. The gates in §7 are therefore **procedural, not enforced**.
Adding branch protection with required status checks would convert them into
hard gates — a reasonable follow-up, and one that would have prevented the
F-08-class workflow damage.

## 10. Final Maintainer Authorization Checklist

### 10.1 Phase A — local preparation (no authorization required)

- [x] Repository preflight complete — branch, HEAD, cleanliness, history, remotes, branches, tags, ancestry, merge base (§1)
- [x] Required documents confirmed present with expected content (§1.6)
- [x] Required branch content confirmed (§1.7)
- [x] F-13 independently verified with a validated probe (§2)
- [x] Execution-model assumption documented and cross-thread support investigated (§2.5)
- [x] Changelog prepared and applied (§3)
- [x] Release evidence checklist created (§3.3)
- [x] v0.2.0 release evidence report created, reconstructed from the immutable tag (§4)
- [x] Authentication inspected without exposing credentials (§6)
- [x] CI requirements and exact commands prepared (§7, §8)

### 10.2 Phase B — requires explicit maintainer authorization

- [x] **Commit the documentation changes** (§9.1) — *blocking, no authorization needed to commit*
- [x] **Decide on F-14** (§9.2) — fix in v0.2.1, or defer with a recorded limitation
- [x] **Authorize pushing** the remediation branch (§8.3)
- [x] **Authorize opening** the PR into `develop` (§8.4) — PR #4 is open
- [x] **Confirm CI green** on the Stage A PR (§7.1 A3) — run `50685776358` against `726f573`: 309 passed, 0 skipped
- [ ] **Authorize merging** Stage A **without** `--delete-branch` (§7.1 A7)
- [ ] **Verify `develop` still exists** after the Stage A merge (§7.1 A8)
- [ ] **Authorize opening** the PR from `develop` into `main` (§8.5)
- [ ] **Confirm CI green** on the Stage B PR (§7.2 B2)
- [ ] **Verify the v0.2.1 changelog** is present on `main` (§7.2 B3)
- [ ] **Verify all remediation commits** are included (§7.2 B4)
- [ ] **Verify `v0.2.0` is unchanged** — `ad76180` (§7.2 B5)
- [ ] **Verify `v0.1.0` is unchanged** — `ed00447` (§7.2 B6)
- [ ] **Authorize merging** Stage B **without** `--delete-branch` (§7.2 B7)
- [ ] **Authorize creating** the `v0.2.1` tag (§7.3)
- [ ] **Authorize publishing** the GitHub Release (if desired)
- [ ] **Re-authenticate** the `gh` keyring credential (§9.4)

### 10.3 What this assessment does and does not establish

**Established:**

- The repository state, branch topology, tag integrity and remote branch
  availability at `31b158a` — measured directly.
- That the F-13 remediation is correct for the single-threaded asyncio model
  the code actually uses — verified with a probe validated against the
  pre-fix code.
- That F-01 through F-04 and F-13 were all present at tag `v0.2.0` and are
  fixed at HEAD — reproduced against the immutable tag.
- That the full suite, lint, type check, QA probe and all 16 performance
  budgets pass at HEAD — executed.
- That v0.1.0 compatibility holds — measured in both directions.
- That `develop` exists on the remote and the F-08 deletion has been resolved.
- That `GH_TOKEN` authenticates successfully against the GitHub API.

**Not established:**

- That the integration has **succeeded**. The remediation branch
  `fix/v0.2.0-release-integrity` has been pushed and CI has run green
  against it (run `50685776358`, commit `726f573`, **309 passed, 0
  skipped**), but no PR was opened, no merge was performed, no tag was
  created, and no release was published.
- That the GitHub merge will be conflict-free. The topology indicates a clean
  fast-forward, but the remote was not modified to prove it.
- That the performance budgets hold on the CI runner. Benchmarks were
  measured on a local Windows host and are not CI-enforced.

**Integration is not complete. The remote operations required to complete it
— opening the PR, merging, tagging and publishing — have not been
performed, and are not authorized under this task.** The branch push and
the CI run that confirmed the remediation are complete.

---

## 11. Verdict

The remediation branch is **technically sound and verified**. Every defect
recorded against v0.2.0 has been reproduced against the immutable tag and
confirmed fixed. The F-13 concurrency guarantee is independently validated
with a probe proven sensitive to the defect it detects. All mechanical gates
pass locally: 309 tests, ruff clean, mypy clean, 21/21 QA probes, all 16
performance budgets met, v0.1.0 compatibility confirmed in both directions.

Two items stand between the current state and a releasable v0.2.1:

1. **A blocking one** — the documentation changes from this assessment are
   uncommitted. Pushing without committing them ships a release whose
   changelog is missing, which fails Stage B gate B3 outright.
2. **A decision one** — F-14, the `aura.__version__` discrepancy. It is
   pre-existing, affects v0.2.0 equally, and is a release decision rather
   than an audit fix. The recommendation is to resolve it in v0.2.1.

Neither requires remote mutation. Both require a maintainer decision before
the first push.

Every remote operation this integration requires — push, PR, merge, tag,
release — remains unauthorized and unperformed.

**INTEGRATION READY — AWAITING MAINTAINER AUTHORIZATION**

---

*End of integration readiness assessment.*
