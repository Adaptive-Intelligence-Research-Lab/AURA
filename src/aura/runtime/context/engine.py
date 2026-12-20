"""
Context Engine — AURA-009

Constructs the runtime's active understanding of the current situation.

The engine assembles context from injected sources, ranks it by
priority, removes redundancy, compresses it to fit a budget, and
represents it as a Context Graph.

Relevance ranking is pluggable: a `ScoringStrategy` implementation
scores each candidate. The default scorer is deterministic so ranking
is testable without embeddings or any external service.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any, ClassVar, Protocol
from uuid import UUID

from ...models.context import (
    Context,
    ContextGraph,
    ContextNode,
    ContextNodeType,
    PriorityScore,
)
from ...models.events import Event, EventType
from ..event_bus.bus import EventBus

logger = logging.getLogger(__name__)


class ScoringStrategy(Protocol):
    """
    Strategy used to score context candidates for priority.

    Implementations SHALL return a score in [0.0, 1.0] where a
    higher value indicates higher priority.
    """

    def score(
        self,
        content: Any,
        node_type: ContextNodeType,
        goal: str,
    ) -> PriorityScore:
        """Score a single context candidate."""
        ...


class DefaultScoringStrategy:
    """
    Deterministic scoring based on declared signals.

    A candidate may declare its own factor values through a
    `priority` mapping. Any factor that is not declared is derived
    from the candidate's type and age.
    """

    #: Relative weight of each factor in the overall score.
    WEIGHTS: ClassVar[dict[str, float]] = {
        "relevance": 0.35,
        "recency": 0.15,
        "confidence": 0.20,
        "importance": 0.20,
        "dependency": 0.10,
    }

    def score(
        self,
        content: Any,
        node_type: ContextNodeType,
        goal: str,
    ) -> PriorityScore:
        """Score a context candidate deterministically."""
        declared: dict[str, Any] = {}
        if isinstance(content, dict) and isinstance(content.get("priority"), dict):
            declared = content["priority"]

        relevance = float(declared.get("relevance", self._base_relevance(node_type)))
        confidence = float(declared.get("confidence", 0.8))
        importance = float(declared.get("importance", 0.5))
        dependency = float(declared.get("dependency", 0.0))
        recency = float(declared.get("recency", self._recency(content)))
        cost = float(declared.get("cost", 1.0))

        overall = (
            relevance * self.WEIGHTS["relevance"]
            + recency * self.WEIGHTS["recency"]
            + confidence * self.WEIGHTS["confidence"]
            + importance * self.WEIGHTS["importance"]
            + dependency * self.WEIGHTS["dependency"]
        )

        return PriorityScore(
            relevance=relevance,
            recency=recency,
            confidence=confidence,
            importance=importance,
            dependency=dependency,
            cost=cost,
            overall=overall,
        )

    @staticmethod
    def _base_relevance(node_type: ContextNodeType) -> float:
        """Return the default relevance for a context category."""
        match node_type:
            case ContextNodeType.SESSION:
                return 0.9
            case ContextNodeType.USER:
                return 0.7
            case ContextNodeType.MEMORY:
                return 0.6
            case ContextNodeType.PROJECT:
                return 0.5
            case ContextNodeType.RUNTIME:
                return 0.4
            case ContextNodeType.DEVICE:
                return 0.3
            case ContextNodeType.ENVIRONMENT:
                return 0.2

    @staticmethod
    def _recency(content: Any) -> float:
        """Derive a recency factor from an optional timestamp."""
        if isinstance(content, dict):
            timestamp = content.get("timestamp")
            if isinstance(timestamp, datetime):
                age_s = (datetime.now(UTC) - timestamp).total_seconds()
                return max(0.0, min(1.0, 1.0 - age_s / 3600.0))
        return 0.5


class ContextSource(Protocol):
    """
    A provider of context candidates (AURA-009 §6).

    Sources are injected so the engine does not depend on the Memory,
    Planning or Device subsystems, which land in later releases.
    """

    def candidates(self, goal: str) -> list[ContextNode]:
        """Return candidate context nodes for a goal."""
        ...


class InMemoryContextSource:
    """
    A simple in-memory context source.

    Useful for tests and for the v0.2.0 runtime, where no external
    memory engine exists yet.
    """

    def __init__(self, nodes: list[ContextNode] | None = None) -> None:
        self._nodes = list(nodes or [])

    def add(self, node: ContextNode) -> ContextNode:
        """Add a node to the source."""
        self._nodes.append(node)
        return node

    def candidates(self, goal: str) -> list[ContextNode]:
        """Return all candidate nodes."""
        return list(self._nodes)


class ContextEngine:
    """
    Builds, updates and expires runtime context (AURA-009).

    The engine does not perform reasoning and does not store
    long-term knowledge.

    Args:
        event_bus: The bus used to publish context lifecycle events
        scoring_strategy: Strategy used to rank candidates
        max_tokens: Default context budget in tokens
        retrieval_depth: Maximum number of nodes retrieved per source
    """

    def __init__(
        self,
        event_bus: EventBus,
        scoring_strategy: ScoringStrategy | None = None,
        max_tokens: int = 4096,
        retrieval_depth: int = 3,
    ) -> None:
        self._event_bus = event_bus
        self._scoring = scoring_strategy or DefaultScoringStrategy()
        self._max_tokens = max_tokens
        self._retrieval_depth = retrieval_depth

        self._sources: list[ContextSource] = []
        self._contexts: dict[UUID, Context] = {}

    # --- Sources ---

    def register_source(self, source: ContextSource) -> None:
        """Register a context source."""
        self._sources.append(source)
        logger.info(f"Context source registered: {type(source).__name__}")

    # --- Construction ---

    async def build_context(
        self,
        goal: str,
        session_id: UUID | None = None,
        correlation_id: UUID | None = None,
        max_tokens: int | None = None,
    ) -> Context:
        """
        Construct a context for a goal.

        Runs the pipeline from AURA-009 §7: identify required
        knowledge, retrieve sources, rank, remove redundancy,
        compress, and generate the context graph.

        Args:
            goal: The objective the context is built for
            session_id: The owning session, if any
            correlation_id: Correlation id for event propagation
            max_tokens: Optional override of the token budget

        Returns:
            The constructed context
        """
        budget = self._max_tokens if max_tokens is None else max_tokens

        candidates = self._retrieve(goal)
        ranked = self._rank(candidates, goal)
        deduplicated = self._remove_redundancy(ranked)

        graph = self._build_graph(deduplicated)

        context = Context(
            graph=graph,
            goal=goal,
            budget_tokens=budget,
            used_tokens=self._estimate_tokens(deduplicated),
            version=1,
        )
        if correlation_id is not None:
            context.correlation_id = correlation_id

        if context.used_tokens > budget:
            context.compress(budget)

        self._contexts[context.id] = context

        await self._publish(
            EventType.CONTEXT_BUILT,
            context,
            {
                "session_id": str(session_id) if session_id else None,
                "nodes": len(graph.nodes),
                "used_tokens": context.used_tokens,
                "budget_tokens": budget,
            },
        )
        logger.info(
            f"Context built for goal: {len(graph.nodes)} nodes, "
            f"{context.used_tokens}/{budget} tokens"
        )
        return context

    async def update_context(
        self,
        context: Context,
        goal: str | None = None,
        correlation_id: UUID | None = None,
    ) -> Context:
        """
        Update a context in response to a runtime signal.

        The context is rebuilt from current sources and given a new
        version, preserving the original id.

        Args:
            context: The context to update
            goal: Optional replacement goal
            correlation_id: Correlation id for event propagation

        Returns:
            The updated context
        """
        effective_goal = goal if goal is not None else context.goal

        candidates = self._retrieve(effective_goal)
        ranked = self._rank(candidates, effective_goal)
        deduplicated = self._remove_redundancy(ranked)

        context.graph = self._build_graph(deduplicated)
        context.goal = effective_goal
        context.used_tokens = self._estimate_tokens(deduplicated)
        context.version += 1

        if context.used_tokens > context.budget_tokens:
            context.compress(context.budget_tokens)

        await self._publish(
            EventType.CONTEXT_UPDATED,
            context,
            {"version": context.version, "nodes": len(context.graph.nodes)},
        )
        return context

    async def expire_context(self, context: Context) -> Context:
        """
        Expire a context, discarding its content.

        Args:
            context: The context to expire

        Returns:
            The expired context
        """
        context.graph = ContextGraph()
        context.used_tokens = 0
        context.version += 1

        await self._publish(EventType.CONTEXT_EXPIRED, context)
        logger.info(f"Context expired: {context.id}")
        return context

    # --- Retrieval ---

    def retrieve(
        self,
        context: Context,
        limit: int | None = None,
        node_type: ContextNodeType | None = None,
    ) -> list[ContextNode]:
        """
        Retrieve the highest-priority nodes from a context.

        Args:
            context: The context to retrieve from
            limit: Maximum number of nodes to return
            node_type: Optional filter on node category

        Returns:
            The matching nodes, ordered by descending priority
        """
        nodes = context.graph.ordered_nodes()

        if node_type is not None:
            nodes = [n for n in nodes if n.node_type == node_type]

        if limit is None:
            limit = self._retrieval_depth

        return nodes[:limit]

    def get(self, context_id: UUID) -> Context | None:
        """Return a tracked context by id."""
        return self._contexts.get(context_id)

    # --- Internals ---

    def _retrieve(self, goal: str) -> list[ContextNode]:
        """Collect candidates from every registered source."""
        candidates: list[ContextNode] = []
        for source in self._sources:
            candidates.extend(source.candidates(goal))
        return candidates

    def _rank(self, candidates: list[ContextNode], goal: str) -> list[ContextNode]:
        """Score and sort candidates by descending priority."""
        for node in candidates:
            node.priority = self._scoring.score(node.content, node.node_type, goal)
        return sorted(
            candidates,
            key=lambda n: n.priority.overall,
            reverse=True,
        )

    @staticmethod
    def _remove_redundancy(nodes: list[ContextNode]) -> list[ContextNode]:
        """Drop nodes whose content duplicates an earlier node."""
        seen: set[str] = set()
        unique: list[ContextNode] = []

        for node in nodes:
            key = ContextEngine._dedup_key(node.content)
            if key in seen:
                continue
            seen.add(key)
            unique.append(node)

        return unique

    @staticmethod
    def _dedup_key(content: Any) -> str:
        """
        Build the identity key used to detect duplicate content.

        Priority signals are scoring metadata, not content, so they
        are excluded from the key. Two nodes describing the same
        information are therefore recognised as duplicates even when
        they were scored differently.
        """
        if isinstance(content, dict):
            payload = {k: v for k, v in content.items() if k != "priority"}
            return str(sorted(payload.items()))
        return str(content)

    @staticmethod
    def _build_graph(nodes: list[ContextNode]) -> ContextGraph:
        """
        Assemble ranked nodes into a context graph.

        The highest-priority node becomes the root. Remaining nodes
        are attached to the root, preserving priority order.
        """
        graph = ContextGraph()

        if not nodes:
            return graph

        root = nodes[0]
        graph.add_node(root)
        graph.root_id = root.id

        for node in nodes[1:]:
            graph.add_node(node, parent_id=root.id)

        return graph

    @staticmethod
    def _estimate_tokens(nodes: list[ContextNode]) -> int:
        """Estimate the token cost of a node set."""
        total = 0
        for node in nodes:
            total += int(node.priority.cost)
        return total

    async def _publish(
        self,
        event_type: EventType,
        context: Context,
        extra_payload: dict | None = None,
    ) -> None:
        """Publish a context event with correlation_id propagation."""
        payload: dict[str, Any] = {
            "context_id": str(context.id),
            "goal": context.goal,
            "version": context.version,
        }
        if extra_payload:
            payload.update(extra_payload)

        await self._event_bus.publish(
            Event(
                event_type=event_type,
                source="context_engine",
                payload=payload,
                correlation_id=context.correlation_id,
            )
        )
