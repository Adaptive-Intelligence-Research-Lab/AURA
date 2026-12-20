"""
Resource Manager — AURA-011

Allocates computational, cognitive, and runtime resources.

Resource figures are *declared* budgets supplied by configuration and
callers. The manager never probes host hardware, which keeps allocation
deterministic and testable offline.

The allocation pipeline follows AURA-011 §8: estimate complexity,
estimate cost, check availability, allocate, monitor, release.

The manager does not perform reasoning, planning, or execution
scheduling. It provides allocation decisions to the Agent Scheduler.
"""
from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from ...models.events import Event, EventType
from ...models.resources import (
    ComplexityEstimate,
    ContextBudget,
    EnergyState,
    ModelTier,
    ResourceAllocation,
    ResourceBudget,
)
from ..event_bus.bus import EventBus

logger = logging.getLogger(__name__)


class ResourceManager:
    """
    Allocates runtime resources (AURA-011).

    Args:
        event_bus: The bus used to publish resource lifecycle events
        capacity: Total declared capacity available for allocation
        enable_degradation: Whether exhaustion degrades instead of failing
    """

    def __init__(
        self,
        event_bus: EventBus,
        capacity: ResourceBudget | None = None,
        enable_degradation: bool = True,
    ) -> None:
        self._event_bus = event_bus
        self._capacity = capacity or ResourceBudget(
            cpu_units=8.0,
            gpu_units=2.0,
            memory_mb=4096.0,
            tokens=100000,
        )
        self._enable_degradation = enable_degradation

        self._available = ResourceBudget(
            cpu_units=self._capacity.cpu_units,
            gpu_units=self._capacity.gpu_units,
            memory_mb=self._capacity.memory_mb,
            tokens=self._capacity.tokens,
        )
        self._allocations: dict[UUID, ResourceAllocation] = {}
        self._energy = EnergyState()

    # --- Capacity ---

    @property
    def available(self) -> ResourceBudget:
        """Return the currently available capacity."""
        return self._available

    @property
    def capacity(self) -> ResourceBudget:
        """Return the total declared capacity."""
        return self._capacity

    def set_energy_state(self, energy: EnergyState) -> None:
        """
        Update the energy conditions considered during allocation.

        Args:
            energy: The new energy state
        """
        self._energy = energy

    # --- Estimation ---

    def estimate_complexity(self, task: Any) -> ComplexityEstimate:
        """
        Estimate the complexity of a task (AURA-011 §7).

        The estimate is derived from declarative signals — declared
        step count, payload size and dependency count — so that it is
        deterministic and needs no model inference.

        Args:
            task: The task to estimate

        Returns:
            The complexity estimate
        """
        signals: dict[str, Any] = {}

        payload = getattr(task, "payload", None) or {}
        steps = payload.get("steps") if isinstance(payload, dict) else None
        signals["steps"] = float(steps or 0.0)

        signals["payload_size"] = float(len(payload) if isinstance(payload, dict) else 0)
        signals["dependencies"] = float(len(getattr(task, "depends_on", []) or []))

        # Normalize each signal into [0, 1] and blend them.
        step_component = min(1.0, signals["steps"] / 10.0)
        size_component = min(1.0, signals["payload_size"] / 20.0)
        dependency_component = min(1.0, signals["dependencies"] / 5.0)

        score = (
            step_component * 0.6
            + size_component * 0.25
            + dependency_component * 0.15
        )

        return ComplexityEstimate(score=score, signals=signals)

    def estimate_cost(self, estimate: ComplexityEstimate) -> ResourceBudget:
        """
        Estimate the resource cost of a task (AURA-011 §8).

        Cost scales with the estimated complexity and the selected
        cognitive tier.

        Args:
            estimate: The complexity estimate

        Returns:
            The resource budget required to run the task
        """
        tier = estimate.tier()

        # Higher tiers consume proportionally more of every dimension.
        tier_multiplier = {
            ModelTier.RULE: 0.25,
            ModelTier.SMALL: 0.5,
            ModelTier.LARGE: 1.0,
            ModelTier.PLANNER: 1.5,
        }[tier]

        return ResourceBudget(
            cpu_units=round(estimate.score * 4.0 * tier_multiplier, 4),
            gpu_units=round(estimate.score * 2.0 * tier_multiplier, 4),
            memory_mb=round(estimate.score * 1024.0 * tier_multiplier, 2),
            tokens=int(estimate.score * 8000 * tier_multiplier),
        )

    def select_model(self, estimate: ComplexityEstimate) -> ModelTier:
        """
        Select the cognitive tier for a task (AURA-011 §9).

        Low-energy conditions downgrade the selection one tier so that
        the runtime does not over-consume compute.

        Args:
            estimate: The complexity estimate

        Returns:
            The selected model tier
        """
        tier = estimate.tier()

        if self._energy.low_energy:
            lower = [t for t in (ModelTier.RULE, ModelTier.SMALL, ModelTier.LARGE, ModelTier.PLANNER)]
            index = max(0, lower.index(tier) - 1)
            tier = lower[index]

        return tier

    # --- Allocation ---

    async def allocate(
        self,
        task: Any,
        correlation_id: UUID | None = None,
    ) -> ResourceAllocation:
        """
        Allocate resources for a task (AURA-011 §8).

        When the request cannot be satisfied, the manager degrades to
        a reduced allocation rather than failing outright, provided
        degradation is enabled.

        Args:
            task: The task requesting resources
            correlation_id: Correlation id for event propagation

        Returns:
            The granted allocation

        Raises:
            RuntimeError: If the request cannot be satisfied and
                degradation is disabled
        """
        estimate = self.estimate_complexity(task)
        cost = self.estimate_cost(estimate)
        tier = self.select_model(estimate)

        task_id = getattr(task, "id", None)
        allocation = ResourceAllocation(task_id=task_id, tier=tier, budget=cost)

        if not cost.fits_within(self._available):
            if not self._enable_degradation:
                await self._publish(
                    EventType.RESOURCE_EXHAUSTED,
                    allocation,
                    {"task_id": str(task_id) if task_id else None},
                    correlation_id,
                )
                raise RuntimeError(
                    "Insufficient resources: "
                    f"requested {cost}, available {self._available}"
                )

            cost = self._degrade(cost)
            allocation.budget = cost
            allocation.degraded = True

            await self._publish(
                EventType.RESOURCE_EXHAUSTED,
                allocation,
                {
                    "task_id": str(task_id) if task_id else None,
                    "degraded": True,
                },
                correlation_id,
            )

        self._available = self._available.subtract(cost)
        self._allocations[allocation.id] = allocation

        await self._publish(
            EventType.RESOURCE_ALLOCATED,
            allocation,
            {
                "task_id": str(task_id) if task_id else None,
                "tier": tier.value,
                "degraded": allocation.degraded,
            },
            correlation_id,
        )
        logger.info(
            f"Resources allocated: tier={tier.value} degraded={allocation.degraded}"
        )
        return allocation

    async def release(
        self,
        allocation: ResourceAllocation,
        correlation_id: UUID | None = None,
    ) -> None:
        """
        Release an allocation, returning capacity to the pool.

        Args:
            allocation: The allocation to release
            correlation_id: Correlation id for event propagation
        """
        if allocation.id not in self._allocations:
            return

        del self._allocations[allocation.id]

        self._available = ResourceBudget(
            cpu_units=self._available.cpu_units + allocation.budget.cpu_units,
            gpu_units=self._available.gpu_units + allocation.budget.gpu_units,
            memory_mb=self._available.memory_mb + allocation.budget.memory_mb,
            tokens=self._available.tokens + allocation.budget.tokens,
        )
        self._available = ResourceBudget(
            cpu_units=min(self._available.cpu_units, self._capacity.cpu_units),
            gpu_units=min(self._available.gpu_units, self._capacity.gpu_units),
            memory_mb=min(self._available.memory_mb, self._capacity.memory_mb),
            tokens=min(self._available.tokens, self._capacity.tokens),
        )

        await self._publish(
            EventType.RESOURCE_RELEASED,
            allocation,
            {
                "task_id": str(allocation.task_id) if allocation.task_id else None,
                "tier": allocation.tier.value,
            },
            correlation_id,
        )
        logger.info("Resources released")

    # --- Context budget ---

    def calculate_context_budget(
        self,
        max_tokens: int | None = None,
        retrieval_depth: int = 3,
        compression_strategy: str = "priority",
        reuse_cache: bool = True,
    ) -> ContextBudget:
        """
        Calculate the context budget (AURA-011 §10).

        The budget is bounded by both the configured context limit and
        the tokens currently available in the resource pool.

        Args:
            max_tokens: Optional explicit context limit
            retrieval_depth: Maximum retrieval depth
            compression_strategy: Compression strategy to apply
            reuse_cache: Whether cached context may be reused

        Returns:
            The calculated context budget
        """
        limit = max_tokens if max_tokens is not None else 4096

        # Never allocate more context than the pool can currently serve.
        limit = min(limit, max(0, self._available.tokens))

        return ContextBudget(
            max_tokens=limit,
            retrieval_depth=retrieval_depth,
            compression_strategy=compression_strategy,
            reuse_cache=reuse_cache,
        )

    # --- Internals ---

    @staticmethod
    def _degrade(cost: ResourceBudget) -> ResourceBudget:
        """Reduce a request to a fraction of its original size."""
        return ResourceBudget(
            cpu_units=round(cost.cpu_units * 0.5, 4),
            gpu_units=round(cost.gpu_units * 0.5, 4),
            memory_mb=round(cost.memory_mb * 0.5, 2),
            tokens=int(cost.tokens * 0.5),
        )

    async def _publish(
        self,
        event_type: EventType,
        allocation: ResourceAllocation,
        extra_payload: dict | None = None,
        correlation_id: UUID | None = None,
    ) -> None:
        """Publish a resource event with correlation_id propagation."""
        payload: dict[str, Any] = {
            "allocation_id": str(allocation.id),
            "tier": allocation.tier.value,
        }
        if extra_payload:
            payload.update(extra_payload)

        await self._event_bus.publish(
            Event(
                event_type=event_type,
                source="resource_manager",
                payload=payload,
                correlation_id=correlation_id or allocation.correlation_id,
            )
        )
