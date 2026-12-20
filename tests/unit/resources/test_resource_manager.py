"""Tests for the Resource Manager — AURA-011."""
import pytest

from aura.models.events import Event, EventType
from aura.models.resources import (
    ComplexityEstimate,
    EnergyState,
    ModelTier,
    ResourceBudget,
)
from aura.models.task import Task
from aura.runtime.event_bus.bus import EventBus
from aura.runtime.resources.manager import ResourceManager


class TestComplexityEstimation:
    """Tests for AURA-011 §7 complexity estimation."""

    def test_estimate_is_deterministic(self):
        """The same task yields the same complexity estimate."""
        manager = ResourceManager.__new__(ResourceManager)
        task = Task(name="work", payload={"steps": 5, "other": 1})

        first = manager.estimate_complexity(task)
        second = manager.estimate_complexity(task)

        assert first.score == second.score

    def test_complexity_increases_with_signals(self):
        """More declared signals produce a higher complexity score."""
        manager = ResourceManager.__new__(ResourceManager)

        simple = manager.estimate_complexity(Task(name="s", payload={"steps": 1}))
        complex_task = manager.estimate_complexity(
            Task(name="c", payload={"steps": 10, "a": 1, "b": 2, "c": 3, "d": 4})
        )

        assert complex_task.score > simple.score
        assert 0.0 <= simple.score <= 1.0


class TestModelSelection:
    """Tests for AURA-011 §9 model selection."""

    def test_tier_maps_to_complexity(self):
        """Complexity score maps onto the expected cognitive tier."""
        assert ComplexityEstimate(score=0.1).tier() == ModelTier.RULE
        assert ComplexityEstimate(score=0.4).tier() == ModelTier.SMALL
        assert ComplexityEstimate(score=0.6).tier() == ModelTier.LARGE
        assert ComplexityEstimate(score=0.9).tier() == ModelTier.PLANNER

    def test_tier_ordering(self):
        """Tiers are ordered by ascending capability."""
        assert ModelTier.RULE.rank < ModelTier.SMALL.rank
        assert ModelTier.SMALL.rank < ModelTier.LARGE.rank
        assert ModelTier.LARGE.rank < ModelTier.PLANNER.rank

    @pytest.mark.asyncio
    async def test_low_energy_downgrades_tier(self):
        """Low-energy conditions downgrade the selected tier by one."""
        bus = EventBus()
        await bus.start()
        manager = ResourceManager(bus)

        normal = manager.select_model(ComplexityEstimate(score=0.9))
        manager.set_energy_state(
            EnergyState(battery_level=0.05, charging=False, thermal_state="hot")
        )
        degraded = manager.select_model(ComplexityEstimate(score=0.9))

        assert normal == ModelTier.PLANNER
        assert degraded == ModelTier.LARGE


class TestAllocation:
    """Tests for the AURA-011 §8 allocation pipeline."""

    @pytest.mark.asyncio
    async def test_allocate_returns_allocation(self):
        """Allocating resources returns a granted allocation."""
        bus = EventBus()
        await bus.start()
        manager = ResourceManager(bus)

        task = Task(name="work", payload={"steps": 2})
        allocation = await manager.allocate(task)

        assert allocation.task_id == task.id
        assert allocation.degraded is False

    @pytest.mark.asyncio
    async def test_allocate_consumes_capacity(self):
        """An allocation reduces the available capacity."""
        bus = EventBus()
        await bus.start()
        manager = ResourceManager(bus)

        before = manager.available.cpu_units
        allocation = await manager.allocate(Task(name="work", payload={"steps": 4}))

        assert manager.available.cpu_units < before
        assert manager.available.cpu_units == before - allocation.budget.cpu_units

    @pytest.mark.asyncio
    async def test_allocate_emits_event(self):
        """Allocating publishes ResourceAllocated."""
        bus = EventBus()
        await bus.start()
        received: list[EventType] = []

        async def record(event: Event) -> None:
            received.append(event.event_type)

        bus.subscribe(EventType.RESOURCE_ALLOCATED, record)

        manager = ResourceManager(bus)
        await manager.allocate(Task(name="work"))

        assert received.count(EventType.RESOURCE_ALLOCATED) == 1

    @pytest.mark.asyncio
    async def test_exhaustion_degrades_gracefully(self):
        """When capacity is insufficient, the allocation degrades."""
        bus = EventBus()
        await bus.start()
        manager = ResourceManager(
            bus,
            capacity=ResourceBudget(cpu_units=0.1, gpu_units=0.0, memory_mb=1.0, tokens=10),
            enable_degradation=True,
        )

        allocation = await manager.allocate(Task(name="work", payload={"steps": 10}))

        assert allocation.degraded is True

    @pytest.mark.asyncio
    async def test_exhaustion_emits_event(self):
        """A degraded allocation publishes ResourceExhausted."""
        bus = EventBus()
        await bus.start()
        received: list[EventType] = []

        async def record(event: Event) -> None:
            received.append(event.event_type)

        bus.subscribe(EventType.RESOURCE_EXHAUSTED, record)

        manager = ResourceManager(
            bus,
            capacity=ResourceBudget(cpu_units=0.1, gpu_units=0.0, memory_mb=1.0, tokens=10),
        )

        await manager.allocate(Task(name="work", payload={"steps": 10}))

        assert received.count(EventType.RESOURCE_EXHAUSTED) == 1

    @pytest.mark.asyncio
    async def test_exhaustion_without_degradation_raises(self):
        """With degradation disabled, exhaustion raises."""
        bus = EventBus()
        await bus.start()
        manager = ResourceManager(
            bus,
            capacity=ResourceBudget(cpu_units=0.1, gpu_units=0.0, memory_mb=1.0, tokens=10),
            enable_degradation=False,
        )

        with pytest.raises(RuntimeError):
            await manager.allocate(Task(name="work", payload={"steps": 10}))


class TestRelease:
    """Tests for resource release."""

    @pytest.mark.asyncio
    async def test_release_returns_capacity(self):
        """Releasing an allocation returns its capacity to the pool."""
        bus = EventBus()
        await bus.start()
        manager = ResourceManager(bus)

        before = manager.available.cpu_units
        allocation = await manager.allocate(Task(name="work", payload={"steps": 4}))
        await manager.release(allocation)

        assert manager.available.cpu_units == before

    @pytest.mark.asyncio
    async def test_release_emits_event(self):
        """Releasing publishes ResourceReleased."""
        bus = EventBus()
        await bus.start()
        received: list[EventType] = []

        async def record(event: Event) -> None:
            received.append(event.event_type)

        bus.subscribe(EventType.RESOURCE_RELEASED, record)

        manager = ResourceManager(bus)
        allocation = await manager.allocate(Task(name="work"))
        await manager.release(allocation)

        assert received.count(EventType.RESOURCE_RELEASED) == 1

    @pytest.mark.asyncio
    async def test_release_is_idempotent(self):
        """Releasing an allocation twice does not inflate capacity."""
        bus = EventBus()
        await bus.start()
        manager = ResourceManager(bus)

        before = manager.available.cpu_units
        allocation = await manager.allocate(Task(name="work"))
        await manager.release(allocation)
        await manager.release(allocation)

        assert manager.available.cpu_units == before

    @pytest.mark.asyncio
    async def test_capacity_never_exceeds_total(self):
        """Released capacity is capped at the declared total."""
        bus = EventBus()
        await bus.start()
        manager = ResourceManager(bus)

        allocation = await manager.allocate(Task(name="work"))
        await manager.release(allocation)

        assert manager.available.cpu_units <= manager.capacity.cpu_units
        assert manager.available.tokens <= manager.capacity.tokens

    @pytest.mark.asyncio
    async def test_release_of_unknown_allocation_is_a_no_op(self):
        """Releasing an allocation that was never granted changes nothing."""
        from aura.models.resources import ModelTier, ResourceAllocation, ResourceBudget

        bus = EventBus()
        await bus.start()
        manager = ResourceManager(bus)

        before = manager.available.cpu_units
        stray = ResourceAllocation(
            tier=ModelTier.LARGE,
            budget=ResourceBudget(
                cpu_units=99.0, gpu_units=9.0, memory_mb=99.0, tokens=9999
            ),
        )
        await manager.release(stray)

        assert manager.available.cpu_units == before


class TestContextBudget:
    """Tests for AURA-011 §10 context budgeting."""

    def test_context_budget_uses_configured_limit(self):
        """The context budget honours the configured maximum."""
        manager = ResourceManager.__new__(ResourceManager)
        manager._available = ResourceBudget(
            cpu_units=1.0, gpu_units=1.0, memory_mb=1.0, tokens=100000
        )

        budget = manager.calculate_context_budget(max_tokens=2048)

        assert budget.max_tokens == 2048

    def test_context_budget_bounded_by_available_tokens(self):
        """The context budget never exceeds the tokens available."""
        manager = ResourceManager.__new__(ResourceManager)
        manager._available = ResourceBudget(
            cpu_units=1.0, gpu_units=1.0, memory_mb=1.0, tokens=500
        )

        budget = manager.calculate_context_budget(max_tokens=4096)

        assert budget.max_tokens == 500

    def test_context_budget_carries_strategy(self):
        """The context budget carries retrieval depth and strategy."""
        manager = ResourceManager.__new__(ResourceManager)
        manager._available = ResourceBudget(
            cpu_units=1.0, gpu_units=1.0, memory_mb=1.0, tokens=1000
        )

        budget = manager.calculate_context_budget(
            max_tokens=512,
            retrieval_depth=5,
            compression_strategy="aggressive",
            reuse_cache=False,
        )

        assert budget.retrieval_depth == 5
        assert budget.compression_strategy == "aggressive"
        assert budget.reuse_cache is False
