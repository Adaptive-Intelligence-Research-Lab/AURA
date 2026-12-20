"""Tests for the Context Engine — AURA-009."""
import pytest

from aura.models.context import ContextNode, ContextNodeType, PriorityScore
from aura.models.events import Event, EventType
from aura.runtime.context.engine import (
    ContextEngine,
    DefaultScoringStrategy,
    InMemoryContextSource,
)
from aura.runtime.event_bus.bus import EventBus


def make_node(
    content: str,
    node_type: ContextNodeType = ContextNodeType.SESSION,
    priority: dict | None = None,
) -> ContextNode:
    """Build a context node carrying optional priority signals."""
    body: dict = {"text": content}
    if priority is not None:
        body["priority"] = priority

    return ContextNode(
        content=body,
        node_type=node_type,
        title=content,
    )


class TestContextConstruction:
    """Tests for the AURA-009 §7 construction pipeline."""

    @pytest.mark.asyncio
    async def test_build_context_creates_graph(self):
        """Building a context produces a populated graph."""
        bus = EventBus()
        await bus.start()
        engine = ContextEngine(bus)

        source = InMemoryContextSource([make_node("goal context")])
        engine.register_source(source)

        context = await engine.build_context("do the thing")

        assert len(context.graph.nodes) == 1
        assert context.graph.root_id is not None
        assert context.goal == "do the thing"

    @pytest.mark.asyncio
    async def test_build_context_emits_event(self):
        """Building a context publishes ContextBuilt."""
        bus = EventBus()
        await bus.start()
        received: list[EventType] = []

        async def record(event: Event) -> None:
            received.append(event.event_type)

        bus.subscribe(EventType.CONTEXT_BUILT, record)

        engine = ContextEngine(bus)
        engine.register_source(InMemoryContextSource([make_node("node")]))

        await engine.build_context("goal")

        assert received.count(EventType.CONTEXT_BUILT) == 1

    @pytest.mark.asyncio
    async def test_build_context_without_sources_is_empty(self):
        """Building with no sources yields an empty graph."""
        bus = EventBus()
        await bus.start()
        engine = ContextEngine(bus)

        context = await engine.build_context("goal")

        assert context.graph.nodes == {}

    @pytest.mark.asyncio
    async def test_nodes_are_linked_to_root(self):
        """Non-root nodes are attached to the highest-priority node."""
        bus = EventBus()
        await bus.start()
        engine = ContextEngine(bus)

        source = InMemoryContextSource(
            [
                make_node("first", priority={"relevance": 0.9}),
                make_node("second", priority={"relevance": 0.5}),
                make_node("third", priority={"relevance": 0.2}),
            ]
        )
        engine.register_source(source)

        context = await engine.build_context("goal")

        root = context.graph.nodes[context.graph.root_id]
        assert len(root.children) == 2


class TestContextRanking:
    """Tests for AURA-009 §9 prioritization."""

    @pytest.mark.asyncio
    async def test_nodes_ordered_by_priority(self):
        """Nodes are ordered by descending priority score."""
        bus = EventBus()
        await bus.start()
        engine = ContextEngine(bus)

        source = InMemoryContextSource(
            [
                make_node("low", priority={"relevance": 0.1, "importance": 0.1}),
                make_node("high", priority={"relevance": 1.0, "importance": 1.0}),
                make_node("mid", priority={"relevance": 0.5, "importance": 0.5}),
            ]
        )
        engine.register_source(source)

        context = await engine.build_context("goal")
        titles = [node.title for node in context.nodes()]

        assert titles == ["high", "mid", "low"]

    def test_default_scorer_produces_bounded_score(self):
        """The default scorer returns a score within [0.0, 1.0]."""
        scorer = DefaultScoringStrategy()

        score = scorer.score({"text": "x"}, ContextNodeType.SESSION, "goal")

        assert 0.0 <= score.overall <= 1.0
        assert isinstance(score, PriorityScore)

    def test_default_scorer_honours_declared_factors(self):
        """Declared priority factors influence the overall score."""
        scorer = DefaultScoringStrategy()

        high = scorer.score(
            {"priority": {"relevance": 1.0, "importance": 1.0}},
            ContextNodeType.SESSION,
            "goal",
        )
        low = scorer.score(
            {"priority": {"relevance": 0.0, "importance": 0.0}},
            ContextNodeType.SESSION,
            "goal",
        )

        assert high.overall > low.overall

    @pytest.mark.asyncio
    async def test_custom_scoring_strategy_is_used(self):
        """An injected scoring strategy drives the ranking."""
        bus = EventBus()
        await bus.start()

        class InvertedStrategy:
            def score(self, content, node_type, goal):
                return PriorityScore(relevance=1.0, overall=1.0 - content["text"].count("x") / 10)

        engine = ContextEngine(bus, scoring_strategy=InvertedStrategy())
        engine.register_source(
            InMemoryContextSource([make_node("xxxx"), make_node("x")])
        )

        context = await engine.build_context("goal")
        titles = [node.title for node in context.nodes()]

        assert titles == ["x", "xxxx"]


class TestContextRedundancy:
    """Tests for redundancy removal."""

    @pytest.mark.asyncio
    async def test_duplicate_content_removed(self):
        """Nodes with duplicate content are collapsed."""
        bus = EventBus()
        await bus.start()
        engine = ContextEngine(bus)

        source = InMemoryContextSource(
            [
                make_node("same", priority={"relevance": 0.9}),
                make_node("same", priority={"relevance": 0.5}),
            ]
        )
        engine.register_source(source)

        context = await engine.build_context("goal")

        assert len(context.graph.nodes) == 1


class TestContextLifecycle:
    """Tests for AURA-009 §10 lifecycle."""

    @pytest.mark.asyncio
    async def test_update_context_increments_version(self):
        """Updating a context increments its version."""
        bus = EventBus()
        await bus.start()
        engine = ContextEngine(bus)
        engine.register_source(InMemoryContextSource([make_node("node")]))

        context = await engine.build_context("goal")
        updated = await engine.update_context(context)

        assert updated.version == context.version
        assert updated.version == 2

    @pytest.mark.asyncio
    async def test_update_context_emits_event(self):
        """Updating a context publishes ContextUpdated."""
        bus = EventBus()
        await bus.start()
        received: list[EventType] = []

        async def record(event: Event) -> None:
            received.append(event.event_type)

        bus.subscribe(EventType.CONTEXT_UPDATED, record)

        engine = ContextEngine(bus)
        engine.register_source(InMemoryContextSource([make_node("node")]))

        context = await engine.build_context("goal")
        await engine.update_context(context)

        assert received.count(EventType.CONTEXT_UPDATED) == 1

    @pytest.mark.asyncio
    async def test_expire_context_clears_graph(self):
        """Expiring a context discards its content."""
        bus = EventBus()
        await bus.start()
        engine = ContextEngine(bus)
        engine.register_source(InMemoryContextSource([make_node("node")]))

        context = await engine.build_context("goal")
        expired = await engine.expire_context(context)

        assert expired.graph.nodes == {}
        assert expired.used_tokens == 0

    @pytest.mark.asyncio
    async def test_expire_context_emits_event(self):
        """Expiring a context publishes ContextExpired."""
        bus = EventBus()
        await bus.start()
        received: list[EventType] = []

        async def record(event: Event) -> None:
            received.append(event.event_type)

        bus.subscribe(EventType.CONTEXT_EXPIRED, record)

        engine = ContextEngine(bus)
        engine.register_source(InMemoryContextSource([make_node("node")]))

        context = await engine.build_context("goal")
        await engine.expire_context(context)

        assert received.count(EventType.CONTEXT_EXPIRED) == 1


class TestContextRetrieval:
    """Tests for context retrieval and compression."""

    @pytest.mark.asyncio
    async def test_retrieve_respects_limit(self):
        """Retrieval returns no more nodes than the limit."""
        bus = EventBus()
        await bus.start()
        engine = ContextEngine(bus)

        source = InMemoryContextSource(
            [make_node(f"node-{i}", priority={"relevance": 1.0 - i / 100}) for i in range(10)]
        )
        engine.register_source(source)

        context = await engine.build_context("goal")
        retrieved = engine.retrieve(context, limit=3)

        assert len(retrieved) == 3

    @pytest.mark.asyncio
    async def test_retrieve_filters_by_type(self):
        """Retrieval can filter on the node category."""
        bus = EventBus()
        await bus.start()
        engine = ContextEngine(bus)

        source = InMemoryContextSource(
            [
                make_node("session", node_type=ContextNodeType.SESSION),
                make_node("memory", node_type=ContextNodeType.MEMORY),
            ]
        )
        engine.register_source(source)

        context = await engine.build_context("goal")
        retrieved = engine.retrieve(context, node_type=ContextNodeType.MEMORY)

        assert [node.title for node in retrieved] == ["memory"]

    @pytest.mark.asyncio
    async def test_context_compresses_to_budget(self):
        """A context over budget is compressed by dropping low-priority nodes."""
        bus = EventBus()
        await bus.start()
        engine = ContextEngine(bus)

        source = InMemoryContextSource(
            [
                make_node(
                    f"node-{i}",
                    priority={"relevance": 1.0 - i / 10, "cost": 100},
                )
                for i in range(10)
            ]
        )
        engine.register_source(source)

        context = await engine.build_context("goal", max_tokens=250)

        assert context.used_tokens <= 250
        assert len(context.graph.nodes) < 10
