# AURA - Adaptive Unified Reasoning Agent

> The flagship project of the **Adaptive Intelligence Research Lab (AIR Lab)**

AURA is a research-grade, offline-first adaptive intelligence platform. The long-term goal is a personal AI operating environment capable of reasoning, remembering, planning, learning, reflecting, and autonomously executing tasks across multiple devices.

**Current Status:** v0.2.1 — Runtime Kernel (Session, Context, Scheduling, Resources, Governance)

---

## Quick Start

```bash
# Clone
git clone https://github.com/Adaptive-Intelligence-Research-Lab/AURA.git
cd AURA

# Create virtual environment (requires Python 3.11+)
python -m venv .venv311
.venv311\Scripts\activate  # Windows
# source .venv311/bin/activate  # Linux/Mac

# Install
pip install -e ".[dev]"

# Run tests
pytest tests/ -v

# Lint
ruff check src/ tests/

# Type check
mypy src/aura/ --ignore-missing-imports
```

---

## What's Implemented (v0.2.1)

The Runtime Kernel coordinates the runtime's cognitive workspace for each user interaction, on top of the v0.1 Runtime Core.

### Runtime Core (v0.1.0)

| Component | Description |
|-----------|-------------|
| **EventBus** | Async publish/subscribe event distribution with error isolation |
| **CapabilityRegistry** | Dynamic capability registration, resolution, and lookup |
| **StateManager** | Event-driven lifecycle tracking with validated state transitions |
| **GovernanceGate** | Allow/deny policy engine for capability access control |
| **CapabilityExecutor** | Orchestrates validate → governance → execute lifecycle |
| **AURARuntime** | Central kernel coordinating all subsystems |
| **3 Providers** | `core.echo`, `core.system_info`, `core.sleep` |

### Runtime Kernel (v0.2.0)

| Component | Description |
|-----------|-------------|
| **SessionManager** | Session lifecycle, concurrent-session isolation, timeout policy, recovery |
| **ContextEngine** | Context construction, priority ranking, Context Graph, compression, expiry |
| **AgentScheduler** | DAG-based task execution, dependency resolution, bounded parallelism, retries |
| **ResourceManager** | Complexity estimation, allocation pipeline, model-tier selection, degradation |
| **Extended Governance** | Policy rules, risk scoring, and a complete audit trail over every decision |

### Validation

- **309 tests** — all passing (282 unit, 17 integration, 10 E2E)
- **ruff** — all checks passed
- **mypy** — 0 errors (44 source files)
- **v0.2.1 benchmarks** — all 16 architecture-spec budgets met on the v0.2.1 tree (fastest: model selection 0.0002ms p50; slowest: dependency resolution 0.82ms p50)
- **v0.1 baseline re-measured** — 255,017–258,074 events/sec, 4.5μs p50 latency, 0.03ms action execution

---

## Repository Structure

```
AURA/
├── src/aura/                          # Runtime implementation (v0.2.0)
│   ├── models/                        #   Data models
│   │   ├── actions.py                 #     Action model
│   │   ├── events.py                  #     Event model
│   │   ├── capabilities.py            #     Capability model
│   │   ├── execution.py               #     ExecutionResult model
│   │   ├── state.py                   #     State enums
│   │   ├── config.py                  #     Configuration model
│   │   ├── session.py                 #     Session model
│   │   ├── context.py                 #     Context model
│   │   ├── task.py                    #     Task model
│   │   ├── resources.py               #     Resource model
│   │   ├── policy.py                  #     Policy model
│   │   └── errors.py                  #     Error types
│   ├── runtime/                       #   Runtime components
│   │   ├── kernel.py                  #     AURARuntime orchestrator
│   │   ├── event_bus/                 #     Async event bus
│   │   ├── governance/                #     Governance gate
│   │   ├── registry/                  #     Capability registry
│   │   ├── state/                     #     State manager
│   │   ├── session/                   #     Session manager
│   │   ├── context/                   #     Context engine
│   │   ├── scheduler/                 #     Agent scheduler
│   │   └── resources/                 #     Resource manager
│   ├── execution/                     #   Execution layer
│   │   ├── executor.py                #     Capability executor
│   │   └── providers/                 #     echo, system_info, sleep
│   └── observability/                 #   Observability (stubs)
│       ├── logger.py                  #     Logger wrapper
│       ├── metrics.py                 #     MetricsCollector
│       └── tracing.py                 #     TraceContext
├── tests/                             # Test suite (309 tests)
│   ├── unit/                          #   Unit tests (models, runtime, execution, observability, session, context, scheduler, resources, adversarial)
│   ├── integration/                   #   Integration tests
│   └── e2e/                           #   End-to-end tests
├── benchmarks/                        # Performance benchmarks
│   ├── event_bus/                     #   Event Bus benchmark (v0.1 baseline)
│   └── kernel/                        #   Runtime Kernel benchmark (v0.2 budgets)
├── research/                          # Research artifacts
│   ├── experiments/                   #   E-001, E-002, E-003
│   └── docs/research/                 #   Release review, evidence, retrospective
├── adr/                               # Architecture Decision Records
│   └── ADR-001-runtime-kernel-composition.md
├── docs/                              # Documentation
│   ├── architecture/                  #   System architecture
│   ├── specifications/                #   Spec documents (AURA-SPEC-001 through 010)
│   ├── implementation/                #   Implementation results and compliance
│   ├── audits/                        #   Release integrity audits and evidence
│   │   ├── AURA-v0.2.0-final-integrity-audit.md
│   │   ├── AURA-v0.2.0-release-evidence.md
│   │   ├── AURA-v0.2.1-release-candidate-review.md
│   │   ├── AURA-v0.2.1-release-evidence-checklist.md
│   │   ├── AURA-v0.2.1-integration-readiness.md
│   │   └── AURA-v0.2.1-final-release-freeze.md
│   └── research/                      #   Release artifacts
│       ├── AURA-v0.1.0-Release-Review.md
│       ├── AURA-v0.1.0-Evidence-Report.md
│       └── AURA-v0.1.0-Architectural-Retrospective.md
├── configs/                           # Configuration files
│   └── default.yaml                   #   Default configuration
├── examples/                          # Example scripts
├── pyproject.toml                     # Project configuration
├── CONTRIBUTING.md                    # Contributing guidelines
├── ROADMAP.md                         # Project milestones
└── CHANGELOG.md                       # Release history
```

---

## Architecture Overview

The platform is designed in layers:

1. **Interaction Layer** — Voice, Text, Vision, API
2. **Runtime Kernel** — Event Bus, State Manager, Governance Engine, Capability Registry
3. **Cognitive Services** — Reasoning, Memory, Planning, Learning, Reflection
4. **Execution Layer** — Desktop, Android, Browser, Terminal Agents
5. **Storage Layer** — Memory Store, Cache, Knowledge Graph, Vector Store

Currently implemented: **Runtime Kernel** (layer 2, core components).

For detailed architecture documentation, see [docs/architecture/](docs/architecture/).

---

## Documentation

| Document | Description |
|----------|-------------|
| [Contributing Guidelines](CONTRIBUTING.md) | Branching strategy, commit conventions, PR workflow |
| [Architecture](docs/architecture/) | System architecture specifications |
| [Specifications](docs/specifications/) | AURA-SPEC-001 through 010 |
| [Implementation](docs/implementation/) | v0.1.0 results and compliance review |
| [Release Review](docs/research/AURA-v0.1.0-Release-Review.md) | v0.1.0 release review and approval |
| [Evidence Report](docs/research/AURA-v0.1.0-Evidence-Report.md) | v0.1.0 validation evidence |
| [Architectural Retrospective](docs/research/AURA-v0.1.0-Architectural-Retrospective.md) | v0.1.0 post-release analysis |
| [Changelog](CHANGELOG.md) | Release history |
| [Roadmap](ROADMAP.md) | Project milestones |

---

## Development

- **Python 3.11+** required
- **Commit format:** [Conventional Commits](https://www.conventionalcommits.org/)
  ```
  feat(runtime): add event bus
  fix(executor): resolve governance bypass
  docs(spec): update AURA-SPEC-003
  test(models): add action model tests
  ```
- **Branches:** Feature branches → `develop`, Documentation → `main`
- See [CONTRIBUTING.md](CONTRIBUTING.md) for full details

---

## License

AIR Lab Research License

---

**Adaptive Intelligence Research Lab**
