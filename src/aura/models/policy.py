"""
Policy Model — AURA-012

Represents governance policies, risk assessments, and audit records.

Governance decisions are evaluated against an ordered set of policy
rules, scored for operational risk, and recorded in an audit trail.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any
from uuid import UUID, uuid4


class PolicyEffect(str, Enum):
    """
    Effect a matched policy rule has on a decision (AURA-012 §8).
    """
    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_CONFIRMATION = "require_confirmation"


class RiskLevel(str, Enum):
    """
    Coarse risk classification derived from a risk score.
    """
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @classmethod
    def from_score(cls, score: float) -> RiskLevel:
        """Classify a numeric risk score."""
        if score < 0.25:
            return cls.LOW
        if score < 0.55:
            return cls.MEDIUM
        if score < 0.8:
            return cls.HIGH
        return cls.CRITICAL


@dataclass
class PolicyRule:
    """
    A single governance rule.

    A rule matches when every populated matcher equals the
    corresponding attribute of the action under evaluation. Rules
    with no matchers match every action.
    """
    rule_id: str
    effect: PolicyEffect = PolicyEffect.ALLOW
    capabilities: list[str] = field(default_factory=list)
    sessions: list[str] = field(default_factory=list)
    principals: list[str] = field(default_factory=list)
    risk_threshold: float | None = None
    priority: int = 0
    description: str = ""

    def matches(
        self,
        capability_id: str,
        session_id: str | None,
        principal: str | None,
    ) -> bool:
        """
        Return True when this rule applies to the given action attributes.

        Args:
            capability_id: The capability being requested
            session_id: The session the action belongs to, if any
            principal: The acting principal, if any
        """
        if self.capabilities and capability_id not in self.capabilities:
            return False
        if self.sessions and session_id is not None and session_id not in self.sessions:
            return False
        return not (
            self.principals
            and principal is not None
            and principal not in self.principals
        )


@dataclass
class Policy:
    """
    An ordered collection of policy rules.

    Rules are evaluated by descending priority. The first rule that
    matches determines the outcome.
    """
    policy_id: str
    rules: list[PolicyRule] = field(default_factory=list)
    description: str = ""
    id: UUID = field(default_factory=uuid4)

    def ordered_rules(self) -> list[PolicyRule]:
        """Return rules ordered by descending priority, stable within a priority."""
        return [
            rule
            for _, rule in sorted(
                enumerate(self.rules),
                key=lambda pair: (-pair[1].priority, pair[0]),
            )
        ]

    def match(
        self,
        capability_id: str,
        session_id: str | None = None,
        principal: str | None = None,
    ) -> PolicyRule | None:
        """
        Return the highest-priority rule matching the given attributes.

        Args:
            capability_id: The capability being requested
            session_id: The session the action belongs to, if any
            principal: The acting principal, if any
        """
        for rule in self.ordered_rules():
            if rule.matches(capability_id, session_id, principal):
                return rule
        return None


@dataclass
class GovernanceContext:
    """
    Ambient information supplied to a governance evaluation.

    The context is optional. When absent, the gate evaluates the
    action using capability identity alone, preserving v0.1 semantics.
    """
    session_id: str | None = None
    principal: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass
class RiskAssessment:
    """
    Operational risk evaluation for an action (AURA-012 §9).

    The score is normalized to [0.0, 1.0]. The level is derived
    from that score.
    """
    score: float = 0.0
    factors: dict[str, Any] = field(default_factory=dict)

    @property
    def level(self) -> RiskLevel:
        """Return the coarse risk classification."""
        return RiskLevel.from_score(self.score)


@dataclass
class AuditEntry:
    """
    A record of a governance decision (AURA-012 §10).

    Every decision — allow or deny — SHALL produce one audit entry so
    that runtime activity is fully reconstructable.
    """
    action_id: str
    capability_id: str
    allowed: bool
    reason: str | None = None
    risk_score: float = 0.0
    matched_policy: str | None = None
    session_id: str | None = None
    principal: str | None = None
    id: UUID = field(default_factory=uuid4)
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
