"""
Context Model — AURA-009

Represents the runtime's active understanding of the current situation.

Context is modelled as a graph of typed nodes rather than a flat
prompt, enabling selective expansion and retrieval.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any
from uuid import UUID, uuid4


class ContextNodeType(str, Enum):
    """
    Categories of context element (AURA-009 §6).
    """
    USER = "user"
    SESSION = "session"
    MEMORY = "memory"
    PROJECT = "project"
    DEVICE = "device"
    ENVIRONMENT = "environment"
    RUNTIME = "runtime"


@dataclass
class PriorityScore:
    """
    Priority assigned to a context element (AURA-009 §9).

    Each factor is normalized to the range [0.0, 1.0]. The overall
    score is a weighted combination of the factors.
    """
    relevance: float = 0.0
    recency: float = 0.0
    confidence: float = 0.0
    importance: float = 0.0
    dependency: float = 0.0
    cost: float = 0.0
    overall: float = 0.0


@dataclass
class ContextNode:
    """
    A single element within a Context Graph.

    A node carries typed content, a priority score, and the
    identifiers of its parent and children.
    """
    content: Any
    node_type: ContextNodeType = ContextNodeType.SESSION
    title: str = ""
    priority: PriorityScore = field(default_factory=PriorityScore)
    children: list[UUID] = field(default_factory=list)
    parent_id: UUID | None = None
    id: UUID = field(default_factory=uuid4)

    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class ContextGraph:
    """
    A structured, hierarchical representation of context.

    The graph owns its nodes. Nodes reference each other by id, and
    the root id identifies the entry point for traversal.
    """
    nodes: dict[UUID, ContextNode] = field(default_factory=dict)
    root_id: UUID | None = None
    version: int = 1
    id: UUID = field(default_factory=uuid4)

    def add_node(
        self,
        node: ContextNode,
        parent_id: UUID | None = None,
    ) -> ContextNode:
        """
        Insert a node into the graph, optionally linking it to a parent.

        Args:
            node: The node to insert
            parent_id: The parent node id, if any

        Returns:
            The inserted node
        """
        parent = parent_id if parent_id is not None else self.root_id
        node.parent_id = parent
        self.nodes[node.id] = node

        if parent is not None and parent in self.nodes:
            self.nodes[parent].children.append(node.id)
        elif self.root_id is None:
            self.root_id = node.id

        return node

    def get(self, node_id: UUID) -> ContextNode | None:
        """Retrieve a node by id."""
        return self.nodes.get(node_id)

    def children_of(self, node_id: UUID) -> list[ContextNode]:
        """Return the direct children of a node."""
        node = self.nodes.get(node_id)
        if node is None:
            return []
        return [self.nodes[cid] for cid in node.children if cid in self.nodes]

    def ordered_nodes(self) -> list[ContextNode]:
        """
        Return all nodes ordered by descending priority score.

        Ties are broken by creation time so ordering is deterministic.
        """
        return sorted(
            self.nodes.values(),
            key=lambda n: (n.priority.overall, n.created_at),
            reverse=True,
        )


@dataclass
class Context:
    """
    A constructed context snapshot.

    Each context carries a graph, the version it was derived from,
    and the budget it was built under.
    """
    graph: ContextGraph = field(default_factory=ContextGraph)
    goal: str = ""
    budget_tokens: int = 0
    used_tokens: int = 0
    version: int = 1
    id: UUID = field(default_factory=uuid4)
    correlation_id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def nodes(self) -> list[ContextNode]:
        """Return the graph's nodes ordered by priority."""
        return self.graph.ordered_nodes()

    def compress(self, max_tokens: int) -> int:
        """
        Drop the lowest-priority nodes until the context fits the budget.

        Returns:
            The number of tokens removed.
        """
        if max_tokens <= 0 or self.used_tokens <= max_tokens:
            return 0

        removed = 0
        for node in reversed(self.graph.ordered_nodes()):
            if self.used_tokens <= max_tokens:
                break
            if node.id == self.graph.root_id:
                continue
            cost = int(node.priority.cost)
            self.graph.nodes.pop(node.id, None)
            self.used_tokens = max(0, self.used_tokens - cost)
            removed += cost

        return removed
