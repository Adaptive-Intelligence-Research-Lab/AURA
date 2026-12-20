# ADR-001: Runtime Kernel Composition (v0.2.0)

**Status:** Accepted
**Date:** 2026-12-20
**Deciders:** Adaptive Intelligence Research Lab (AIR Lab)
**Supersedes:** —
**Affects:** AURA v0.2.0 (Runtime Kernel), specs AURA-008 → AURA-012

---

## Context

AURA v0.1.0 delivered the **Runtime Core**: an event-driven capability execution framework built from an `EventBus`, `StateManager`, `CapabilityRegistry`, `GovernanceGate`, and `CapabilityExecutor`, composed by the `AURARuntime` kernel.

The architecture set (AURA-008 → AURA-012) had already specified the **Runtime Kernel** — the layer that coordinates a user's cognitive workspace: sessions, context, task scheduling, resource allocation, and richer governance. v0.2.0 implements that layer.

Two constraints shaped every decision:

- **The v0.1 public API is a compatibility contract.** v0.2.0 is a feature release under Semantic Versioning; the `AURARuntime` public surface and the existing test suite remain valid and unchanged in behaviour.
- **AURA is offline-first.** Nothing in the kernel may depend on a network service, an LLM, or host hardware probing.

## Decision

### 1. Additive, layered composition

Each new subsystem lives in its own package under `src/aura/runtime/`, mirroring the existing `runtime/event_bus/`, `runtime/registry/`, `runtime/state/`, and `runtime/governance/` layout:

| Package | Component | Spec |
|---------|-----------|------|
| `runtime/session/` | `SessionManager` | AURA-008 |
| `runtime/context/` | `ContextEngine` | AURA-009 |
| `runtime/scheduler/` | `AgentScheduler` | AURA-010 |
| `runtime/resources/` | `ResourceManager` | AURA-011 |
| `runtime/governance/` | `GovernanceGate` (extended) | AURA-012 |

`AURARuntime` remains a **composition root**: it constructs, wires, and exposes subsystems, but absorbs none of their logic. Subsystem behaviour is reachable through the new `sessions`, `context_engine`, `resources`, and `scheduler` accessors, which mirror the existing property style.

**Rejected:** placing subsystem logic directly in the kernel. It would make the kernel a god object and make the subsystems untestable in isolation.

### 2. Event-driven lifecycle signalling

Every lifecycle transition publishes exactly one event on the shared `EventBus`, following the existing PascalCase `EventType` naming convention. `correlation_id` is propagated through every new event, preserving the traceability property that the v0.1 event-reconstruction experiment depends on.

The v0.2.0 vocabulary adds 23 event types across five groups: session, context, task, resource, and governance.

**Rejected:** direct method calls between components for lifecycle signalling. Event publication keeps the components decoupled and makes the runtime reconstructable from its event stream.

### 3. Dependency injection, no globals

Components receive the `EventBus` — and each other, where the architecture requires it — through constructor injection, mirroring `CapabilityExecutor(event_bus=…, governance=…)`. No component reaches for a module-level singleton.

### 4. Models live in `src/aura/models/`

New dataclasses and enums follow the conventions of `models/actions.py` and `models/state.py`. New lifecycle enums (`SessionState`, `TaskState`, `ContextState`, `ResourceState`) use the existing `str, Enum` pattern so state values serialize directly as event payloads.

### 5. Governance extension is strictly additive

The v0.1 resolution order — **explicit allow > explicit deny > default policy** — is retained exactly. v0.2.0 layers three capabilities on top:

- **Policy rules** (`Policy` / `PolicyRule`) matched on capability, session, or principal.
- **Risk scoring**, computed from declared risk factors as weighted data.
- **An audit trail**, recording exactly one entry per decision — allow and deny alike.

`GovernanceDecision` gained only optional fields with defaults (`risk_score`, `matched_policy`, `audit_id`, `requires_confirmation`), so existing construction sites and call sites continue to work. `check()` keeps its original signature and accepts an optional `GovernanceContext` defaulting to `None`.

**Rejected:** replacing the allow/deny sets with a policy-only model. The v0.1 sets are the fast path and the documented contract.

### 6. Deterministic, DAG-based scheduling

A task is a node; an edge is an explicit dependency. Execution order resolves by **dependency readiness, then priority, then insertion order** — fully deterministic and free of ties. Parallelism is bounded by a configurable concurrency limit.

The scheduler coordinates execution only; it makes no domain decisions. Those belong to the Reasoning and Planning Engines in v0.3.0.

### 7. Resources are declared budgets

The Resource Manager models **allocation**, not real hardware. CPU, GPU, memory, and token figures are declared budgets supplied by configuration and callers — the runtime never probes the host. This keeps allocation deterministic and testable offline, consistent with AURA's offline-first principle.

Model selection maps an estimated complexity onto a cognitive tier (`rule` → `small` → `large` → `planner`), expressed as data. Low-energy conditions downgrade the selection by one tier.

### 8. Pluggable context scoring

Priority scoring uses an injectable `ScoringStrategy` protocol with a deterministic default implementation. The default scores relevance, recency, confidence, importance, dependency, and cost. Because the strategy is injectable, relevance ranking is testable **without embeddings** or any external service.

### 9. Configuration is extended, not replaced

`AuraConfig` gained `session`, `context`, `scheduler`, and `resources` sections, all with defaults, so `AuraConfig.from_dict({})` still yields a fully-configured object. `AURARuntime` accepts an optional `AuraConfig`; calling `AURARuntime()` with no arguments behaves exactly as in v0.1.

### 10. Performance budgets are the acceptance gate

Every budget declared in the architecture specs is measured by `benchmarks/kernel/benchmark_runtime_kernel.py` and reported as p50/p95/p99. The v0.1 event-bus baseline (`benchmarks/event_bus/benchmark_event_bus.py`) is left **unmodified** so the two versions stay directly comparable, and any regression in it is a release blocker.

## Consequences

**Positive**

- The kernel gains a complete coordination layer without breaking v0.1 consumers.
- Every subsystem is independently testable and independently replaceable.
- The runtime remains fully offline and deterministic.
- Performance is measured against published budgets rather than asserted.

**Negative**

- The `EventType` enum grows to 32 members. Mitigated by keeping one enum with a documented naming convention.
- The kernel's constructor surface grows. Mitigated by consistent accessor naming.

**Neutral**

- Cognitive services (Reasoning, Memory, Planning, Learning, Reflection) remain out of scope. Their interfaces are satisfied by injected stubs — `InMemoryContextSource` for context, and handler injection for scheduled tasks. The real implementations are v0.3.0 work.

## Verification

| Check | Result |
|-------|--------|
| `pytest tests/ -v` | 309 passed, 0 failed, 0 skipped |
| `ruff check src/ tests/` | Clean |
| `mypy src/aura/ --ignore-missing-imports` | No issues, 44 source files |
| v0.2.1 performance budgets | All 16 met |
| v0.1 event-bus baseline | No regression (255,017–258,074 eps, 4.5μs p50) |
| Package version surfaces | All report `0.2.1` (F-14) |

The test count above was re-verified during the v0.2.0 final integrity
audit. The figure of 258 originally recorded here was incorrect: the
collected count at release was 266, rising to 280 after the audit's
regression tests were added, to 282 after the v0.2.1 release candidate
review added coverage for a concurrent-execution defect, and to 309 after
the F-14 version-integrity remediation added 20 version tests and 7
packaging tests.

## References

- AURA-008 — Session Manager Architecture
- AURA-009 — Context Engine Architecture
- AURA-010 — Agent Scheduler Architecture
- AURA-011 — Resource Manager Architecture
- AURA-012 — Governance Engine Architecture
- AURA-012.5 — Runtime Kernel Reference Architecture
