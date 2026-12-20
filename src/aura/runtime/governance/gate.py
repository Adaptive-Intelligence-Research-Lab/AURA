"""
Governance Engine — AURA-012

Policy enforcement for capability access control.

v0.1 behaviour is preserved exactly: the resolution order is
explicit allow > explicit deny > default policy.

v0.2.0 layers policy rules, operational risk scoring and an audit
trail on top of that behaviour. Every decision — allow or deny —
produces one audit entry, so runtime activity is reconstructable.

The gate SHALL NOT make domain-specific decisions.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from ...models.policy import (
    AuditEntry,
    GovernanceContext,
    Policy,
    PolicyEffect,
    RiskAssessment,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GovernanceDecision:
    """Result of a governance check."""
    allowed: bool
    reason: str | None = None
    risk_score: float | None = None
    matched_policy: str | None = None
    audit_id: str | None = None
    requires_confirmation: bool = False


class GovernanceGate:
    """
    Minimal governance gate for AURA Runtime Core v0.1.
    
    The gate applies a simple allow/deny policy:
    - Default policy (allow or deny)
    - Explicit capability denials override allow
    - Explicit capability allows override deny (takes highest priority)

    Denied actions SHALL NOT reach the capability provider.
    
    The gate SHALL NOT make domain-specific decisions.
    """

    def __init__(self, default_policy: str = "allow"):
        """
        Initialize the governance gate.

        Args:
            default_policy: Either "allow" or "deny".
                            Defaults to "allow".
        """
        if default_policy not in ("allow", "deny"):
            raise ValueError(
                f"Invalid policy: {default_policy}. Must be 'allow' or 'deny'."
            )
        self.default_policy = default_policy
        self._denied_capabilities: set[str] = set()
        self._allowed_capabilities: set[str] = set()
        self._policies: list[Policy] = []
        self._audit_trail: list[AuditEntry] = []
        self._risk_factors: dict[str, float] = {}

    def deny_capability(self, capability_id: str) -> None:
        """
        Explicitly deny a specific capability.

        Denied capabilities will never be allowed,
        regardless of the default policy.

        Args:
            capability_id: The capability to deny
        """
        self._denied_capabilities.add(capability_id)
        self._allowed_capabilities.discard(capability_id)
        logger.info(f"Capability denied: {capability_id}")

    def allow_capability(self, capability_id: str) -> None:
        """
        Explicitly allow a specific capability.

        Allowed capabilities will always be allowed,
        regardless of the default policy.
        This takes precedence over deny.

        Args:
            capability_id: The capability to allow
        """
        self._allowed_capabilities.add(capability_id)
        self._denied_capabilities.discard(capability_id)
        logger.info(f"Capability allowed: {capability_id}")

    # --- Policies ---

    def register_policy(self, policy: Policy) -> Policy:
        """
        Register a policy for evaluation.

        Args:
            policy: The policy to register

        Returns:
            The registered policy
        """
        self._policies.append(policy)
        logger.info(f"Policy registered: {policy.policy_id}")
        return policy

    def list_policies(self) -> list[Policy]:
        """Return all registered policies."""
        return list(self._policies)

    def set_risk_factor(self, name: str, weight: float) -> None:
        """
        Declare a risk factor and its weight.

        Risk factors are declared data, allowing risk to be scored
        deterministically without external services.

        Args:
            name: The factor name
            weight: The factor weight in [0.0, 1.0]
        """
        self._risk_factors[name] = weight

    # --- Risk ---

    def assess_risk(
        self,
        action,
        context: GovernanceContext | None = None,
    ) -> RiskAssessment:
        """
        Assess the operational risk of an action (AURA-012 §9).

        The score is the weighted sum of declared risk factors, where
        each factor's contribution comes from the action's declared
        `risk` mapping. An action that declares no risk signals scores
        zero.

        Args:
            action: The action to assess
            context: Optional ambient governance context

        Returns:
            The risk assessment
        """
        declared: dict[str, Any] = {}
        risk_value = getattr(action, "risk", None)
        if isinstance(risk_value, dict):
            declared = risk_value

        factors: dict[str, Any] = {}
        score = 0.0

        for name, weight in self._risk_factors.items():
            value = float(declared.get(name, 0.0))
            factors[name] = value
            score += value * weight

        if context is not None and context.attributes:
            sensitivity = float(context.attributes.get("sensitivity", 0.0))
            if sensitivity:
                factors["sensitivity"] = sensitivity
                score += sensitivity * 0.25

        score = max(0.0, min(1.0, score))

        return RiskAssessment(score=score, factors=factors)

    # --- Audit ---

    def audit_trail(self) -> list[AuditEntry]:
        """Return the recorded audit entries, oldest first."""
        return list(self._audit_trail)

    def clear_audit_trail(self) -> None:
        """Discard all recorded audit entries."""
        self._audit_trail.clear()

    # --- Evaluation ---

    def check(
        self,
        action,
        context: GovernanceContext | None = None,
    ) -> GovernanceDecision:
        """
        Check whether an action should be allowed.

        Decision logic (in priority order):
        1. Explicit allow list - allowed
        2. Explicit deny list - denied
        3. Registered policy rules - policy effect applies
        4. Default policy - allow/deny

        Args:
            action: The action to check (must have capability_id attribute)
            context: Optional ambient governance context

        Returns:
            GovernanceDecision with allowed=True/False
        """
        cap_id = action.capability_id

        # Explicit allow takes highest priority
        if cap_id in self._allowed_capabilities:
            return self._record(action, context, GovernanceDecision(allowed=True))

        # Explicit deny takes precedence over default
        if cap_id in self._denied_capabilities:
            logger.warning(f"Governance DENIED capability: {cap_id}")
            return self._record(
                action,
                context,
                GovernanceDecision(
                    allowed=False,
                    reason=f"Capability explicitly denied: {cap_id}",
                ),
            )

        # Registered policies are evaluated before the default policy.
        policy_decision = self._check_policies(action, context)
        if policy_decision is not None:
            return self._record(action, context, policy_decision)

        # Apply default policy
        if self.default_policy == "allow":
            return self._record(action, context, GovernanceDecision(allowed=True))
        else:
            return self._record(
                action,
                context,
                GovernanceDecision(
                    allowed=False,
                    reason="Default policy is deny",
                ),
            )

    def _check_policies(
        self,
        action,
        context: GovernanceContext | None,
    ) -> GovernanceDecision | None:
        """Evaluate registered policies, returning None when none match."""
        cap_id = action.capability_id
        session_id = context.session_id if context else None
        principal = context.principal if context else None

        risk = self.assess_risk(action, context)

        for policy in self._policies:
            rule = policy.match(cap_id, session_id, principal)
            if rule is None:
                continue

            # A risk threshold on the rule can deny the action.
            if rule.risk_threshold is not None and risk.score >= rule.risk_threshold:
                return GovernanceDecision(
                    allowed=False,
                    reason=(
                        f"Policy {policy.policy_id} rule {rule.rule_id}: "
                        f"risk {risk.score:.2f} meets threshold "
                        f"{rule.risk_threshold:.2f}"
                    ),
                    risk_score=risk.score,
                    matched_policy=f"{policy.policy_id}:{rule.rule_id}",
                )

            if rule.effect == PolicyEffect.DENY:
                logger.warning(
                    f"Governance DENIED by policy {policy.policy_id} rule {rule.rule_id}"
                )
                return GovernanceDecision(
                    allowed=False,
                    reason=(
                        f"Denied by policy {policy.policy_id} rule {rule.rule_id}"
                    ),
                    risk_score=risk.score,
                    matched_policy=f"{policy.policy_id}:{rule.rule_id}",
                )

            if rule.effect == PolicyEffect.REQUIRE_CONFIRMATION:
                return GovernanceDecision(
                    allowed=True,
                    reason=(
                        f"Policy {policy.policy_id} rule {rule.rule_id} "
                        "requires user confirmation"
                    ),
                    risk_score=risk.score,
                    matched_policy=f"{policy.policy_id}:{rule.rule_id}",
                    requires_confirmation=True,
                )

            if rule.effect != PolicyEffect.ALLOW:
                # An effect that is neither a known allow, deny nor
                # confirmation effect is a malformed rule. Fail closed:
                # a policy that cannot be interpreted SHALL NOT permit
                # execution.
                logger.error(
                    f"Governance DENIED: policy {policy.policy_id} rule "
                    f"{rule.rule_id} has an unrecognised effect "
                    f"{rule.effect!r}"
                )
                return GovernanceDecision(
                    allowed=False,
                    reason=(
                        f"Policy {policy.policy_id} rule {rule.rule_id} has "
                        f"an unrecognised effect: {rule.effect!r}"
                    ),
                    risk_score=risk.score,
                    matched_policy=f"{policy.policy_id}:{rule.rule_id}",
                )

            return GovernanceDecision(
                allowed=True,
                reason=f"Allowed by policy {policy.policy_id} rule {rule.rule_id}",
                risk_score=risk.score,
                matched_policy=f"{policy.policy_id}:{rule.rule_id}",
            )

        return None

    def _record(
        self,
        action,
        context: GovernanceContext | None,
        decision: GovernanceDecision,
    ) -> GovernanceDecision:
        """Record a decision in the audit trail and return it."""
        entry = AuditEntry(
            action_id=str(getattr(action, "id", "")),
            capability_id=action.capability_id,
            allowed=decision.allowed,
            reason=decision.reason,
            risk_score=decision.risk_score or 0.0,
            matched_policy=decision.matched_policy,
            session_id=context.session_id if context else None,
            principal=context.principal if context else None,
        )
        self._audit_trail.append(entry)

        decision = GovernanceDecision(
            allowed=decision.allowed,
            reason=decision.reason,
            risk_score=decision.risk_score,
            matched_policy=decision.matched_policy,
            audit_id=str(entry.id),
            requires_confirmation=decision.requires_confirmation,
        )

        logger.debug(
            f"Governance decision: allowed={decision.allowed} "
            f"capability={action.capability_id} audit={entry.id}"
        )
        return decision
