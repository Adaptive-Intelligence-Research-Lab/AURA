"""
Resource Model — AURA-011

Represents computational, cognitive, and runtime resource budgets.

Resource figures are *declared* budgets supplied by configuration and
callers. The runtime does not probe host hardware, which keeps
allocation deterministic and testable offline.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from uuid import UUID, uuid4


class ModelTier(str, Enum):
    """
    Cognitive resource tiers (AURA-011 §7, §9).

    Tiers are ordered by ascending capability and cost. Selection is
    driven by estimated task complexity, never by an external service.
    """
    RULE = "rule"
    SMALL = "small"
    LARGE = "large"
    PLANNER = "planner"

    @property
    def rank(self) -> int:
        """Return the ordinal rank of the tier."""
        return _TIER_ORDER.index(self)

    def more_capable_than(self, other: ModelTier) -> bool:
        """Return True when this tier outranks another."""
        return self.rank > other.rank


_TIER_ORDER = [ModelTier.RULE, ModelTier.SMALL, ModelTier.LARGE, ModelTier.PLANNER]


@dataclass
class ResourceBudget:
    """
    Declared capacity for a single resource dimension.
    """
    cpu_units: float = 0.0
    gpu_units: float = 0.0
    memory_mb: float = 0.0
    tokens: int = 0

    def fits_within(self, other: ResourceBudget) -> bool:
        """
        Return True when this budget fits inside another budget.

        Args:
            other: The capacity budget to compare against
        """
        return (
            self.cpu_units <= other.cpu_units
            and self.gpu_units <= other.gpu_units
            and self.memory_mb <= other.memory_mb
            and self.tokens <= other.tokens
        )

    def subtract(self, other: ResourceBudget) -> ResourceBudget:
        """Return the remaining capacity after consuming another budget."""
        return ResourceBudget(
            cpu_units=max(0.0, self.cpu_units - other.cpu_units),
            gpu_units=max(0.0, self.gpu_units - other.gpu_units),
            memory_mb=max(0.0, self.memory_mb - other.memory_mb),
            tokens=max(0, self.tokens - other.tokens),
        )


@dataclass
class ComplexityEstimate:
    """
    Estimated complexity of a task (AURA-011 §7).

    The score is a normalized value in [0.0, 1.0] derived from
    declarative signals such as step count and input size.
    """
    score: float = 0.0
    signals: dict[str, Any] = field(default_factory=dict)

    def tier(self) -> ModelTier:
        """Map the complexity score onto a cognitive resource tier."""
        if self.score < 0.25:
            return ModelTier.RULE
        if self.score < 0.55:
            return ModelTier.SMALL
        if self.score < 0.8:
            return ModelTier.LARGE
        return ModelTier.PLANNER


@dataclass
class ResourceAllocation:
    """
    A granted allocation of resources against a task.
    """
    task_id: UUID | None = None
    tier: ModelTier = ModelTier.RULE
    budget: ResourceBudget = field(default_factory=ResourceBudget)
    degraded: bool = False
    id: UUID = field(default_factory=uuid4)
    correlation_id: UUID = field(default_factory=uuid4)


@dataclass
class ContextBudget:
    """
    Context allocation limits (AURA-011 §10).

    Defines maximum context size, retrieval depth, compression
    strategy, and whether cached context may be reused.
    """
    max_tokens: int = 4096
    retrieval_depth: int = 3
    compression_strategy: str = "priority"
    reuse_cache: bool = True


@dataclass
class EnergyState:
    """
    Energy conditions relevant to allocation decisions (AURA-011 §11).
    """
    battery_level: float = 1.0
    thermal_state: str = "nominal"
    charging: bool = True
    power_preference: str = "balanced"

    @property
    def low_energy(self) -> bool:
        """Return True when conditions call for reduced-compute mode."""
        if self.charging:
            return False
        return self.battery_level < 0.2 or self.thermal_state == "hot"
