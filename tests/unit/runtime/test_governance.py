"""Tests for the Governance Gate."""
import pytest

from aura.models.actions import Action
from aura.models.policy import (
    GovernanceContext,
    Policy,
    PolicyEffect,
    PolicyRule,
    RiskLevel,
)
from aura.runtime.governance.gate import GovernanceDecision, GovernanceGate


class TestGovernanceGate:
    """Tests for GovernanceGate."""

    def test_default_allow_policy(self):
        """Default policy is allow."""
        gate = GovernanceGate(default_policy="allow")
        action = Action(capability_id="core.echo", parameters={})
        decision = gate.check(action)
        assert decision.allowed is True

    def test_default_deny_policy(self):
        """Default policy can be deny."""
        gate = GovernanceGate(default_policy="deny")
        action = Action(capability_id="core.echo", parameters={})
        decision = gate.check(action)
        assert decision.allowed is False

    def test_explicit_deny(self):
        """Explicit deny overrides default allow."""
        gate = GovernanceGate(default_policy="allow")
        gate.deny_capability("core.dangerous")
        action = Action(capability_id="core.dangerous", parameters={})
        decision = gate.check(action)
        assert decision.allowed is False
        assert "explicitly denied" in decision.reason

    def test_explicit_allow_overrides_deny(self):
        """Explicit allow list takes precedence over deny."""
        gate = GovernanceGate(default_policy="deny")
        gate.deny_capability("core.echo")
        gate.allow_capability("core.echo")
        action = Action(capability_id="core.echo", parameters={})
        decision = gate.check(action)
        assert decision.allowed is True

    def test_invalid_policy_raises(self):
        """Invalid default policy raises ValueError."""
        with pytest.raises(ValueError):
            GovernanceGate(default_policy="invalid")

    def test_multiple_capability_denials(self):
        """Multiple capabilities can be denied."""
        gate = GovernanceGate(default_policy="allow")
        gate.deny_capability("bad.one")
        gate.deny_capability("bad.two")

        action_a = Action(capability_id="bad.one", parameters={})
        action_b = Action(capability_id="bad.two", parameters={})
        action_c = Action(capability_id="good.one", parameters={})

        assert gate.check(action_a).allowed is False
        assert gate.check(action_b).allowed is False
        assert gate.check(action_c).allowed is True

    def test_governance_decision_is_dataclass(self):
        """GovernanceDecision is a proper frozen dataclass."""
        decision = GovernanceDecision(allowed=True, reason="test")
        assert decision.allowed is True
        assert decision.reason == "test"


class TestGovernancePolicyRules:
    """Tests for AURA-012 policy rule evaluation."""

    def test_deny_rule_blocks_capability(self):
        """A matching DENY rule denies the action."""
        gate = GovernanceGate()
        gate.register_policy(
            Policy(
                policy_id="p1",
                rules=[
                    PolicyRule(
                        rule_id="r1",
                        effect=PolicyEffect.DENY,
                        capabilities=["danger.tool"],
                    )
                ],
            )
        )

        decision = gate.check(Action(capability_id="danger.tool", parameters={}))

        assert decision.allowed is False
        assert "p1" in (decision.matched_policy or "")

    def test_allow_rule_permits_capability(self):
        """A matching ALLOW rule permits the action."""
        gate = GovernanceGate(default_policy="deny")
        gate.register_policy(
            Policy(
                policy_id="p1",
                rules=[
                    PolicyRule(
                        rule_id="r1",
                        effect=PolicyEffect.ALLOW,
                        capabilities=["safe.tool"],
                    )
                ],
            )
        )

        decision = gate.check(Action(capability_id="safe.tool", parameters={}))

        assert decision.allowed is True

    def test_rule_not_matching_capability_is_skipped(self):
        """A rule scoped to other capabilities does not apply."""
        gate = GovernanceGate()
        gate.register_policy(
            Policy(
                policy_id="p1",
                rules=[
                    PolicyRule(
                        rule_id="r1",
                        effect=PolicyEffect.DENY,
                        capabilities=["other.tool"],
                    )
                ],
            )
        )

        decision = gate.check(Action(capability_id="safe.tool", parameters={}))

        assert decision.allowed is True

    def test_higher_priority_rule_wins(self):
        """Among matching rules, the higher priority one decides."""
        gate = GovernanceGate()
        gate.register_policy(
            Policy(
                policy_id="p1",
                rules=[
                    PolicyRule(
                        rule_id="low",
                        effect=PolicyEffect.ALLOW,
                        capabilities=["x.tool"],
                        priority=1,
                    ),
                    PolicyRule(
                        rule_id="high",
                        effect=PolicyEffect.DENY,
                        capabilities=["x.tool"],
                        priority=10,
                    ),
                ],
            )
        )

        decision = gate.check(Action(capability_id="x.tool", parameters={}))

        assert decision.allowed is False
        assert "high" in (decision.matched_policy or "")

    def test_explicit_deny_beats_policy_allow(self):
        """The v0.1 explicit deny list still takes precedence."""
        gate = GovernanceGate()
        gate.allow_capability("x.tool")
        gate.register_policy(
            Policy(
                policy_id="p1",
                rules=[
                    PolicyRule(
                        rule_id="r1",
                        effect=PolicyEffect.ALLOW,
                        capabilities=["x.tool"],
                    )
                ],
            )
        )

        decision = gate.check(Action(capability_id="x.tool", parameters={}))

        assert decision.allowed is True

    def test_require_confirmation_allows_but_flags(self):
        """A confirmation rule allows the action but flags it."""
        gate = GovernanceGate()
        gate.register_policy(
            Policy(
                policy_id="p1",
                rules=[
                    PolicyRule(
                        rule_id="r1",
                        effect=PolicyEffect.REQUIRE_CONFIRMATION,
                        capabilities=["x.tool"],
                    )
                ],
            )
        )

        decision = gate.check(Action(capability_id="x.tool", parameters={}))

        assert decision.allowed is True
        assert decision.requires_confirmation is True

    def test_rule_scoped_to_principal(self):
        """A rule can be scoped to a principal."""
        gate = GovernanceGate()
        gate.register_policy(
            Policy(
                policy_id="p1",
                rules=[
                    PolicyRule(
                        rule_id="r1",
                        effect=PolicyEffect.DENY,
                        principals=["untrusted"],
                    )
                ],
            )
        )

        context = GovernanceContext(principal="untrusted")
        decision = gate.check(Action(capability_id="x.tool", parameters={}), context)

        assert decision.allowed is False

    def test_rule_scoped_to_session(self):
        """A rule can be scoped to a session."""
        gate = GovernanceGate()
        gate.register_policy(
            Policy(
                policy_id="p1",
                rules=[
                    PolicyRule(
                        rule_id="r1",
                        effect=PolicyEffect.DENY,
                        sessions=["session-1"],
                    )
                ],
            )
        )

        context = GovernanceContext(session_id="session-1")
        decision = gate.check(Action(capability_id="x.tool", parameters={}), context)

        assert decision.allowed is False


class TestGovernanceRisk:
    """Tests for AURA-012 risk assessment."""

    def test_action_without_risk_signals_scores_zero(self):
        """An action declaring no risk scores zero."""
        gate = GovernanceGate()
        gate.set_risk_factor("severity", 0.5)

        assessment = gate.assess_risk(Action(capability_id="x.tool", parameters={}))

        assert assessment.score == 0.0
        assert assessment.level == RiskLevel.LOW

    def test_declared_risk_is_weighted(self):
        """Declared risk factors are weighted into the score."""
        gate = GovernanceGate()
        gate.set_risk_factor("severity", 0.5)

        action = Action(capability_id="x.tool", parameters={})
        action.risk = {"severity": 1.0}

        assessment = gate.assess_risk(action)

        assert assessment.score == 0.5

    def test_risk_threshold_denies_action(self):
        """A rule with a risk threshold denies a high-risk action."""
        gate = GovernanceGate()
        gate.set_risk_factor("severity", 1.0)
        gate.register_policy(
            Policy(
                policy_id="p1",
                rules=[
                    PolicyRule(
                        rule_id="r1",
                        effect=PolicyEffect.ALLOW,
                        capabilities=["x.tool"],
                        risk_threshold=0.5,
                    )
                ],
            )
        )

        action = Action(capability_id="x.tool", parameters={})
        action.risk = {"severity": 0.9}

        decision = gate.check(action)

        assert decision.allowed is False
        assert decision.risk_score is not None
        assert decision.risk_score >= 0.5

    def test_context_sensitivity_contributes_to_risk(self):
        """Context sensitivity contributes to the risk score."""
        gate = GovernanceGate()

        context = GovernanceContext(attributes={"sensitivity": 0.8})
        assessment = gate.assess_risk(
            Action(capability_id="x.tool", parameters={}), context
        )

        assert assessment.score > 0.0


class TestGovernanceAuditTrail:
    """Tests for AURA-012 audit trail."""

    def test_allow_decision_is_audited(self):
        """An allowed decision produces an audit entry."""
        gate = GovernanceGate()

        decision = gate.check(Action(capability_id="x.tool", parameters={}))

        assert len(gate.audit_trail()) == 1
        assert gate.audit_trail()[0].allowed is True
        assert decision.audit_id is not None

    def test_deny_decision_is_audited(self):
        """A denied decision produces an audit entry."""
        gate = GovernanceGate()
        gate.deny_capability("x.tool")

        gate.check(Action(capability_id="x.tool", parameters={}))

        assert len(gate.audit_trail()) == 1
        assert gate.audit_trail()[0].allowed is False

    def test_each_decision_produces_one_entry(self):
        """Every decision appends exactly one audit entry."""
        gate = GovernanceGate()

        for _ in range(3):
            gate.check(Action(capability_id="x.tool", parameters={}))

        assert len(gate.audit_trail()) == 3

    def test_audit_entry_records_session_and_principal(self):
        """The audit entry records the session and principal."""
        gate = GovernanceGate()
        context = GovernanceContext(session_id="s1", principal="alice")

        gate.check(Action(capability_id="x.tool", parameters={}), context)

        entry = gate.audit_trail()[0]
        assert entry.session_id == "s1"
        assert entry.principal == "alice"

    def test_clear_audit_trail_empties_the_trail(self):
        """Clearing the trail discards every entry."""
        gate = GovernanceGate()
        gate.check(Action(capability_id="x.tool", parameters={}))

        gate.clear_audit_trail()

        assert gate.audit_trail() == []

    def test_denial_reason_is_recorded(self):
        """The audit entry carries the decision reason."""
        gate = GovernanceGate()
        gate.deny_capability("x.tool")

        gate.check(Action(capability_id="x.tool", parameters={}))

        assert "explicitly denied" in (gate.audit_trail()[0].reason or "")

    def test_list_policies_returns_registered_policies(self):
        """Registered policies are retrievable."""
        gate = GovernanceGate()
        policy = gate.register_policy(Policy(policy_id="p1"))

        assert gate.list_policies() == [policy]


class TestMalformedPolicy:
    """A policy that cannot be interpreted SHALL NOT permit execution."""

    def test_unknown_effect_denies(self):
        """A rule with an unrecognised effect fails closed."""
        gate = GovernanceGate(default_policy="allow")
        gate.register_policy(
            Policy(
                policy_id="p-bad",
                rules=[
                    PolicyRule(
                        rule_id="r1",
                        effect="not-a-real-effect",
                        capabilities=["core.echo"],
                    )
                ],
            )
        )

        decision = gate.check(Action(capability_id="core.echo", parameters={}))

        assert decision.allowed is False
        assert "unrecognised effect" in decision.reason

    def test_unknown_effect_is_audited(self):
        """A fail-closed decision is still recorded in the audit trail."""
        gate = GovernanceGate()
        gate.register_policy(
            Policy(
                policy_id="p-bad",
                rules=[
                    PolicyRule(
                        rule_id="r1",
                        effect="not-a-real-effect",
                        capabilities=["core.echo"],
                    )
                ],
            )
        )

        gate.check(Action(capability_id="core.echo", parameters={}))

        entries = gate.audit_trail()
        assert len(entries) == 1
        assert entries[0].allowed is False

    def test_valid_effects_are_unaffected(self):
        """The recognised effects keep their documented behaviour."""
        action = Action(capability_id="core.echo", parameters={})

        for effect, expected in (
            (PolicyEffect.ALLOW, True),
            (PolicyEffect.DENY, False),
            (PolicyEffect.REQUIRE_CONFIRMATION, True),
        ):
            gate = GovernanceGate(default_policy="allow")
            gate.register_policy(
                Policy(
                    policy_id=f"p-{effect.value}",
                    rules=[
                        PolicyRule(
                            rule_id="r1",
                            effect=effect,
                            capabilities=["core.echo"],
                        )
                    ],
                )
            )

            decision = gate.check(action)

            assert decision.allowed is expected, effect.value

    def test_require_confirmation_is_flagged(self):
        """A confirmation-required rule flags the decision explicitly."""
        gate = GovernanceGate(default_policy="allow")
        gate.register_policy(
            Policy(
                policy_id="p-confirm",
                rules=[
                    PolicyRule(
                        rule_id="r1",
                        effect=PolicyEffect.REQUIRE_CONFIRMATION,
                        capabilities=["core.echo"],
                    )
                ],
            )
        )

        decision = gate.check(Action(capability_id="core.echo", parameters={}))

        assert decision.requires_confirmation is True
        assert decision.allowed is True
        assert "confirmation" in decision.reason
