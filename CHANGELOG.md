# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **Agent loop** — `AGENTS.md` gives every coding agent the same workflow,
  `scripts/check.py` is the single gate for agents, git hooks and CI,
  `scripts/drive.py` drives the real runtime and prints its events, and
  `tests/architecture/` enforces the ADR-001 layering.

### Known Issues

- Overlapping `AgentScheduler.run()` calls cancel tasks whose dependency is
  still running. Present in v0.2.1. See `.agents/tasks/fix-scheduler-overlap.md`.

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
- **Package version reporting is consistent** — the project version was
  declared independently in several places and those declarations had
  drifted: `aura.__version__` reported `0.1.0` while `pyproject.toml`
  and `RuntimeConfig().version` reported `0.2.0`, so a consumer checking
  the running package saw the wrong release. The version now has a single
  canonical declaration in `aura._version`, from which `aura.__version__`,
  `RuntimeConfig().version`, `SessionMetadata.runtime_version` and the
  `core.system_info` capability are all derived, and from which the build
  backend stamps the distribution metadata. This defect was present in
  v0.2.0.

### Changed

- `AgentScheduler.submit()` raises `ValueError` for a dependency that can
  never complete, and `RuntimeError` after the scheduler has been shut
  down.
- `AURARuntime.stop()` cancels in-flight scheduler work before stopping
  the event bus.
- `aura.__version__`, `RuntimeConfig().version`,
  `SessionMetadata.runtime_version` and the `core.system_info`
  `runtime_version` now all report `0.2.1`.
- `pyproject.toml` declares the project version as dynamic; the build
  backend reads it from `src/aura/_version.py` at build time, so the
  distribution metadata and the runtime value cannot drift apart.

### Added

- **43 regression tests** covering the defects above, taking the suite
  from 266 to 309. No test was removed, weakened, or skipped.
  - 16 tests for F-01 through F-04 and F-13.
  - 20 tests for version integrity (F-14), covering the canonical
    declaration, every derived interface, the installed distribution
    metadata, source-checkout imports and the absence of duplicated
    version literals.
  - 7 packaging tests that build a real wheel and source distribution,
    inspect their metadata, and install the wheel into a clean virtual
    environment. These are marked `packaging` and can be deselected with
    `pytest -m "not packaging"`.
- **6 regression probes** added to `qa_probe.py`, one focused check for
  each of F-01, F-02, F-03, F-04, F-13 and F-14, bringing the probe from
  15 to 21 checks. The probe's scope is unchanged in kind: it remains a
  compact behavioural smoke test and does not duplicate the unit suite.
  The new probes were validated against the immutable `v0.2.0` tag, where
  they report 15/21 and fail on exactly the six audited defects.

### Compatibility

- v0.1.0 public API and behaviour unchanged — no breaking changes.
- v0.1.0 suite re-verified against the immutable `v0.1.0` tag: 154/154
  passing. The only three v0.1.0 assertions that differ against v0.2.1
  are the intentional version bump, the 23 added event types, and the
  `core.system_info` `runtime_version` value, which now reports the
  canonical package version rather than the hard-coded `0.1.0` it
  carried in v0.1.0 and v0.2.0.
- All v0.1 surface changes are additive: a new optional parameter, a new
  optional field, or a new dictionary key.

### Audit

- Full findings, evidence, and remediation record:
  `docs/audits/AURA-v0.2.0-final-integrity-audit.md`
- Independent release candidate review, including the concurrency defect
  found by this review:
  `docs/audits/AURA-v0.2.1-release-candidate-review.md`
- Retroactive release evidence for the original v0.2.0 release:
  `docs/audits/AURA-v0.2.0-release-evidence.md`
- v0.2.1 release evidence checklist:
  `docs/audits/AURA-v0.2.1-release-evidence-checklist.md`
- v0.2.1 integration readiness assessment:
  `docs/audits/AURA-v0.2.1-integration-readiness.md`
- v0.2.1 final release freeze report, including the F-14 root-cause
  analysis and packaging verification:
  `docs/audits/AURA-v0.2.1-final-release-freeze.md`
- Integration readiness assessment and maintainer authorization checklist:
  `docs/audits/AURA-v0.2.1-integration-readiness.md`

## [0.2.0] - 2026-12-20

### Added
- **SessionManager** — Session lifecycle (create/suspend/resume/complete/archive), concurrent-session isolation, timeout policy, and recovery of resumable state
- **ContextEngine** — Context construction pipeline, pluggable priority scoring, Context Graph, redundancy removal, compression, versioning, and expiry
- **ResourceManager** — Complexity estimation, resource allocation pipeline, cognitive model-tier selection, context budgeting, energy awareness, and graceful degradation
- **AgentScheduler** — DAG-based task execution with explicit dependencies, priority ordering, bounded parallelism, retry classification, cancellation, and observability counters
- **Extended Governance Engine** — Policy rule evaluation, operational risk scoring, and a complete audit trail over every decision
- **5 Data Model Modules** — session, context, task, resources, policy
- **4 Lifecycle Enums** — `SessionState`, `TaskState`, `ContextState`, `ResourceState`
- **23 New Event Types** — session, context, task, resource, and governance lifecycle events
- **4 Config Sections** — `session`, `context`, `scheduler`, `resources`
- **112 New Tests** — 88 in new unit/integration/E2E suites (session, context, scheduler, resources, governance) plus 24 added to existing suites, taking the total from 154 to 266
- **v0.2.0 Performance Benchmarks** — all 16 architecture-spec budgets measured and met
- **ADR-001** — Runtime Kernel composition decisions

### Changed
- `AURARuntime` now wires the four Runtime Kernel subsystems alongside the v0.1 components
- `AURARuntime` accepts an optional `AuraConfig`; `AURARuntime()` behaves exactly as in v0.1
- `health()` retains all v0.1 keys and adds `sessions`, `scheduler`, and `resources` sections
- `GovernanceDecision` gained optional `risk_score`, `matched_policy`, `audit_id`, and `requires_confirmation` fields
- `GovernanceGate.check()` accepts an optional `GovernanceContext` defaulting to `None`
- `AgentScheduler.shutdown()` cancels in-flight work and refuses new submissions; `AURARuntime.stop()` invokes it

### Fixed
- **Scheduler no longer overwrites terminal task states** — a second `run()` previously replaced a completed task's successful result with a spurious "Blocked by an unsatisfied dependency" failure
- **Scheduler rejects unsatisfiable dependencies at submit time** — depending on a task that already failed or was cancelled is now rejected rather than accepted and silently cancelled later
- **Governance fails closed on a malformed policy** — a rule whose effect is not `allow`, `deny`, or `require_confirmation` is now denied and audited instead of silently permitting execution

### Compatibility
- v0.1 public API and behaviour unchanged — no breaking changes
- v0.1 event-bus baseline re-measured on the v0.2.0 tree: 256,803–260,695 events/sec, 4.5μs p50 latency, 0.03ms action execution
- v0.1.0 suite re-verified against the immutable `v0.1.0` tag: 154/154 passing; the only two v0.1.0 assertions that differ against v0.2.0 are the intentional version bump and the 23 added event types

### Audit
- **Final release integrity audit** — see `docs/audits/AURA-v0.2.0-final-integrity-audit.md` for the full findings, evidence and remediation record

## [0.1.0] - 2026-08-10

### Added
- **EventBus** — Async publish/subscribe event distribution with error isolation
- **CapabilityRegistry** — Dynamic capability registration, resolution, and lookup
- **StateManager** — Event-driven lifecycle tracking with validated state transitions
- **GovernanceGate** — Allow/deny policy engine for capability access control
- **CapabilityExecutor** — Orchestrates validate → governance → execute lifecycle
- **AURARuntime** — Central kernel coordinating all subsystems (initialize/start/execute/health/stop)
- **3 Capability Providers** — `core.echo`, `core.system_info`, `core.sleep`
- **7 Data Models** — actions, events, capabilities, execution, state, config, errors
- **Observability Stubs** — MetricsCollector, TraceContext, Logger
- **154 Tests** — Unit (models, runtime, execution, observability, adversarial), integration, E2E
- **Performance Benchmarks** — 265k events/sec, 4.4μs p50 latency, 0.02ms action execution
- **Research Experiments** — Capability independence, event reconstruction, failure isolation (all SUPPORTED)
- **GitHub Actions CI** — Lint (ruff), type check (mypy), test (pytest) on push/PR
- **Implementation Documentation** — AURA-IMPL-001 results and compliance review

### Changed
- Renamed `RuntimeKernel` to `AURARuntime` with spec-aligned API
- Execution lifecycle fixed to spec order: validate → ACTION_VALIDATED → governance → ACTION_STARTED → execute → COMPLETED/FAILED
- State transitions now include VALIDATED → QUEUED → RUNNING (not bypassed)
- `correlation_id` propagated through all events for traceability

### Fixed
- Governance denial now publishes ACTION_FAILED event (observable failure)
- `datetime.UTC` used consistently (Python 3.11+)

## [0.0.1] - 2026-08-02

### Added
- Initial repository setup
- Documentation framework
- Architecture specifications (AURA-000 through AURA-017)
- Branching strategy and contribution guidelines

[unreleased]: https://github.com/Adaptive-Intelligence-Research-Lab/AURA/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/Adaptive-Intelligence-Research-Lab/AURA/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Adaptive-Intelligence-Research-Lab/AURA/compare/v0.0.1...v0.1.0
[0.0.1]: https://github.com/Adaptive-Intelligence-Research-Lab/AURA/releases/tag/v0.0.1
