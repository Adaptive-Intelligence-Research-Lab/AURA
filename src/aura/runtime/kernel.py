"""
Runtime Kernel — AURA-IMPL-001 §25, §27

The Runtime Kernel is the composition root for the AURA runtime.
It coordinates EventBus, StateManager, CapabilityRegistry,
GovernanceGate, and CapabilityExecutor.

As of v0.2.0 it also wires the Runtime Kernel subsystems:
SessionManager, ContextEngine, ResourceManager and AgentScheduler.

Public API (§27):
    AURARuntime()
    await runtime.initialize()
    await runtime.start()
    result = await runtime.execute(action)
    health = await runtime.health()
    await runtime.stop()
"""
from __future__ import annotations

import logging
import uuid
from typing import Self

from ..execution.executor import CapabilityExecutor
from ..models.actions import Action
from ..models.capabilities import CapabilityProvider
from ..models.config import AuraConfig
from ..models.events import Event, EventType
from ..models.execution import ExecutionResult
from ..models.resources import ResourceBudget
from ..models.state import KernelState
from .context.engine import ContextEngine
from .event_bus.bus import EventBus
from .governance.gate import GovernanceGate
from .registry.capabilities import CapabilityRegistry
from .resources.manager import ResourceManager
from .scheduler.scheduler import AgentScheduler
from .session.manager import SessionManager
from .state.manager import StateManager

logger = logging.getLogger(__name__)


class AURARuntime:
    """
    Central orchestrator for the AURA Runtime Core.

    Lifecycle (§26):
        CREATED → INITIALIZING → READY → EXECUTING → READY → SHUTTING_DOWN → STOPPED
    """

    def __init__(self, config: AuraConfig | None = None) -> None:
        self._config = config or AuraConfig()
        self._event_bus: EventBus | None = None
        self._state_manager: StateManager | None = None
        self._governance: GovernanceGate | None = None
        self._registry: CapabilityRegistry | None = None
        self._executor: CapabilityExecutor | None = None
        self._sessions: SessionManager | None = None
        self._context_engine: ContextEngine | None = None
        self._resources: ResourceManager | None = None
        self._scheduler: AgentScheduler | None = None
        self._initialized: bool = False
        self._started: bool = False
        self._runtime_id: uuid.UUID = uuid.uuid4()

    async def __aenter__(self) -> Self:
        await self.initialize()
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.stop()

    # --- Properties ---

    @property
    def event_bus(self) -> EventBus:
        assert self._event_bus is not None, "Call initialize() first"
        return self._event_bus

    @property
    def state_manager(self) -> StateManager:
        assert self._state_manager is not None, "Call initialize() first"
        return self._state_manager

    @property
    def governance(self) -> GovernanceGate:
        assert self._governance is not None, "Call initialize() first"
        return self._governance

    @property
    def registry(self) -> CapabilityRegistry:
        assert self._registry is not None, "Call initialize() first"
        return self._registry

    @property
    def executor(self) -> CapabilityExecutor:
        assert self._executor is not None, "Call initialize() first"
        return self._executor

    @property
    def sessions(self) -> SessionManager:
        assert self._sessions is not None, "Call initialize() first"
        return self._sessions

    @property
    def context_engine(self) -> ContextEngine:
        assert self._context_engine is not None, "Call initialize() first"
        return self._context_engine

    @property
    def resources(self) -> ResourceManager:
        assert self._resources is not None, "Call initialize() first"
        return self._resources

    @property
    def scheduler(self) -> AgentScheduler:
        assert self._scheduler is not None, "Call initialize() first"
        return self._scheduler

    # --- Lifecycle API (§27) ---

    async def initialize(self) -> None:
        """Initialize all runtime subsystems."""
        if self._initialized:
            raise RuntimeError("AURARuntime already initialized")

        self._event_bus = EventBus()
        self._state_manager = StateManager()
        self._governance = GovernanceGate(default_policy=self._config.governance.default_policy)
        self._registry = CapabilityRegistry()
        self._executor = CapabilityExecutor(
            event_bus=self._event_bus,
            governance=self._governance,
        )

        # v0.2.0 Runtime Kernel subsystems.
        self._sessions = SessionManager(
            event_bus=self._event_bus,
            timeout_ms=self._config.session.timeout_ms,
            max_sessions=self._config.session.max_sessions,
        )
        self._context_engine = ContextEngine(
            event_bus=self._event_bus,
            max_tokens=self._config.context.max_tokens,
            retrieval_depth=self._config.context.retrieval_depth,
        )
        self._resources = ResourceManager(
            event_bus=self._event_bus,
            capacity=ResourceBudget(
                cpu_units=self._config.resources.cpu_units,
                gpu_units=self._config.resources.gpu_units,
                memory_mb=self._config.resources.memory_mb,
                tokens=self._config.resources.tokens,
            ),
            enable_degradation=self._config.resources.enable_degradation,
        )
        self._scheduler = AgentScheduler(
            event_bus=self._event_bus,
            max_concurrency=self._config.scheduler.max_concurrency,
            default_timeout_ms=self._config.scheduler.default_timeout_ms,
        )

        self._initialized = True

    async def start(self) -> None:
        """Start event infrastructure."""
        if not self._initialized:
            raise RuntimeError("Call initialize() before start()")
        if self._started:
            raise RuntimeError("AURARuntime already started")

        for event_type in (
            EventType.ACTION_CREATED,
            EventType.ACTION_VALIDATED,
            EventType.ACTION_STARTED,
            EventType.ACTION_COMPLETED,
            EventType.ACTION_FAILED,
            EventType.RUNTIME_STARTED,
            EventType.RUNTIME_STOPPED,
            EventType.CAPABILITY_REGISTERED,
            EventType.CAPABILITY_UNREGISTERED,
        ):
            self.event_bus.subscribe(event_type, self.state_manager.handle_event)

        await self.event_bus.start()

        await self.event_bus.publish(Event(
            event_type=EventType.RUNTIME_STARTED,
            source="kernel",
            payload={"runtime_id": str(self._runtime_id)},
        ))

        self._started = True

    async def execute(self, action: Action) -> ExecutionResult:
        """Execute an action through the full pipeline."""
        if not self._started:
            raise RuntimeError("AURARuntime not started. Call start() first.")

        cap_id = action.capability_id
        if not self.registry.contains(cap_id):
            raise ValueError(f"Capability not registered: {cap_id}")

        provider = self.registry.resolve(cap_id)

        await self.event_bus.publish(Event(
            event_type=EventType.ACTION_CREATED,
            source="kernel",
            payload={
                "action_id": str(action.id),
                "capability_id": cap_id,
            },
            correlation_id=action.correlation_id,
        ))

        result = await self.executor.execute(action, provider)
        return result

    async def register_capability(self, provider: CapabilityProvider) -> None:
        """Register a capability provider."""
        self.registry.register(provider)

        await self.event_bus.publish(Event(
            event_type=EventType.CAPABILITY_REGISTERED,
            source="kernel",
            payload={"capability_id": provider.metadata.id},
        ))

    async def health(self) -> dict:
        """Return runtime health status (§27)."""
        if not self._initialized:
            # Mirror stop()'s guard: report status rather than raising.
            # A diagnostics call must never crash on an uninitialized runtime.
            return {
                "status": "stopped",
                "initialized": False,
                "started": False,
                "runtime_id": str(self._runtime_id),
                "kernel_state": KernelState.CREATED.value,
                "capabilities": [],
                "sessions": {"active": 0, "max": self._config.session.max_sessions},
                "scheduler": {
                    "queue_length": 0,
                    "active_tasks": 0,
                    "total_tasks": 0,
                    "failure_count": 0,
                    "retry_count": 0,
                    "max_concurrency": self._config.scheduler.max_concurrency,
                },
                "resources": {
                    "available": {
                        "cpu_units": 0.0,
                        "gpu_units": 0.0,
                        "memory_mb": 0.0,
                        "tokens": 0,
                    },
                },
            }

        return {
            "status": "ready" if self._started else "stopped",
            "initialized": self._initialized,
            "started": self._started,
            "runtime_id": str(self._runtime_id),
            "kernel_state": self.state_manager.get_kernel_state().value,
            "capabilities": self.registry.list(),
            "sessions": {
                "active": len(self.sessions.list_sessions()),
                "max": self._config.session.max_sessions,
            },
            "scheduler": self.scheduler.metrics(),
            "resources": {
                "available": {
                    "cpu_units": self.resources.available.cpu_units,
                    "gpu_units": self.resources.available.gpu_units,
                    "memory_mb": self.resources.available.memory_mb,
                    "tokens": self.resources.available.tokens,
                },
            },
        }

    async def stop(self) -> None:
        """Gracefully shut down the runtime."""
        if not self._initialized:
            return

        if self._started:
            await self.event_bus.publish(Event(
                event_type=EventType.RUNTIME_STOPPED,
                source="kernel",
                payload={"runtime_id": str(self._runtime_id)},
            ))
            # Cancel any task that never reached a terminal state so no
            # work is left in flight across the shutdown.
            await self.scheduler.shutdown()
            await self.event_bus.stop()
            self._started = False

        self._initialized = False

    def get_state(self, action_id: str) -> object | None:
        """Get current state of an action."""
        return self.state_manager.get_state(action_id)
