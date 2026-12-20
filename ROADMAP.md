# AURA Roadmap

## Phase 1: Documentation & Architecture ✓

- [x] Repository setup
- [x] Contributing guidelines
- [x] Architecture specifications (AURA-000 through AURA-017)
- [x] Documentation structure

## Phase 2: Runtime Core ✓

- [x] Event Bus implementation
- [x] Capability Registry
- [x] State Manager with lifecycle tracking
- [x] Governance Gate (allow/deny)
- [x] Capability Executor (validate → governance → execute)
- [x] AURARuntime orchestrator
- [x] 3 capability providers (echo, system_info, sleep)
- [x] 154 tests (unit, integration, E2E)
- [x] Performance benchmarks
- [x] Research experiments

**Version:** v0.1.0 — Complete

## Phase 3: Runtime Kernel ✓

- [x] Session Manager
- [x] Context Engine
- [x] Agent Scheduler
- [x] Resource Manager
- [x] Extended Governance Engine
- [x] 309 tests (unit, integration, E2E)
- [x] Performance benchmarks (16 budgets met)
- [x] ADR-001 — Runtime Kernel composition

**Version:** v0.2.0 — Complete

### Phase 3.1: Runtime Kernel Remediation ✓

- [x] F-01 — scheduler preserves terminal task state across repeated runs
- [x] F-02 — governance fails closed on a malformed policy effect
- [x] F-03 — scheduler rejects unsatisfiable dependencies at submit time
- [x] F-04 — scheduler supports clean shutdown
- [x] F-13 — scheduler executes a task exactly once under overlapping runs
- [x] F-14 — package version reported from a single canonical declaration
- [x] 309 tests (unit, integration, E2E)
- [x] Performance benchmarks (16 budgets met)
- [x] Release integrity audits and evidence reports

**Version:** v0.2.1 — Complete

## Phase 4: Cognitive Services

- [ ] Reasoning System
- [ ] Memory System (Episodic, Semantic, Procedural)
- [ ] Planning System
- [ ] Learning System
- [ ] Reflection System

**Target:** v0.3.0

## Phase 5: Planning & Orchestration

- [ ] Adaptive planning engine
- [ ] Task decomposition
- [ ] Goal management
- [ ] Resource allocation

**Target:** v0.4.0

## Phase 6: Desktop Automation

- [ ] Desktop Agent
- [ ] Browser Agent
- [ ] Terminal Agent
- [ ] Plugin Framework

**Target:** v0.5.0

## Phase 7: Mobile Automation

- [ ] Android Agent
- [ ] Cross-device synchronization
- [ ] Mobile-specific optimizations

**Target:** v0.6.0

## Phase 8: Integration & Polish

- [ ] Voice Interface
- [ ] Vision Interface
- [ ] API Layer
- [ ] Performance optimization
- [ ] Security hardening

**Target:** v1.0.0

---

## Milestones

| Version | Milestone | Status |
|---------|-----------|--------|
| v0.1.0 | Runtime Core | ✅ Complete |
| v0.2.0 | Runtime Kernel | ✅ Complete |
| v0.2.1 | Runtime Kernel remediation (F-01…F-04, F-13, F-14) | ✅ Complete |
| v0.3.0 | Memory + Reasoning | 🔄 Next |
| v0.4.0 | Planning | ⏳ Pending |
| v0.5.0 | Desktop automation | ⏳ Pending |
| v0.6.0 | Android automation | ⏳ Pending |
| v1.0.0 | First complete offline agent | ⏳ Pending |

---

## Research Tracks

Parallel research initiatives that may influence the architecture:

- Adaptive Memory Systems
- Cognitive Routing
- Runtime Learning
- Meta-Reasoning
- Context Graphs
- Hybrid Planning

---

**Adaptive Intelligence Research Lab**
