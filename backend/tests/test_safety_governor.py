import pytest

from app.models.enums import ActionTier
from app.models.schemas import ProposedAction
from app.security.safety_governor import (
    ForbiddenActionError,
    SafetyGovernor,
    assert_not_tier_c,
)


def make_action(action_type: str) -> ProposedAction:
    return ProposedAction(
        incident_id="inc-1",
        proposed_by_agent="coordinator",
        action_type=action_type,
        idempotency_key=f"inc-1|{action_type}",
    )


@pytest.mark.parametrize(
    "action_type",
    ["create_incident", "create_task", "notify_shift", "schedule_recheck", "add_evidence"],
)
def test_tier_a_actions_are_autonomous(action_type):
    gov = SafetyGovernor()
    action = make_action(action_type)
    assert gov.classify(action) is ActionTier.TIER_A_AUTONOMOUS
    assert gov.is_executable_autonomously(action)


@pytest.mark.parametrize(
    "action_type",
    ["advise_process_change", "external_escalation", "modify_critical_configuration"],
)
def test_tier_b_actions_require_approval(action_type):
    gov = SafetyGovernor()
    action = make_action(action_type)
    assert gov.classify(action) is ActionTier.TIER_B_APPROVAL_REQUIRED
    assert not gov.is_executable_autonomously(action)


@pytest.mark.parametrize(
    "action_type",
    [
        "modify_chemical_dosing",
        "control_pump",
        "control_valve",
        "bypass_safety_control",
        "invent_regulatory_decision",
        "resolve_incident_without_evidence",
    ],
)
def test_tier_c_actions_are_forbidden_and_unexecutable(action_type):
    gov = SafetyGovernor()
    action = make_action(action_type)
    assert gov.classify(action) is ActionTier.TIER_C_FORBIDDEN
    assert gov.is_forbidden(action)
    with pytest.raises(ForbiddenActionError):
        assert_not_tier_c(action, gov)


def test_unknown_action_type_fails_closed_to_tier_b():
    """An action_type the governor has never seen must never be silently
    auto-approved. Fail closed to Tier B (human approval), not Tier A."""
    gov = SafetyGovernor()
    action = make_action("some_never_before_seen_action")
    assert gov.classify(action) is ActionTier.TIER_B_APPROVAL_REQUIRED
