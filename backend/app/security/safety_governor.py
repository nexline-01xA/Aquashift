"""Safety Governor — the enforcement point described in docs/THREAT_MODEL.md §5.

Design principle: this is NOT "ask the model to be careful." It's a static lookup
table plus a structural guarantee: Tier C action types have no corresponding
function in the executor at all. There is nothing to bypass because there is
nothing to call.

Every classification decision is recorded as an AuditEvent by the caller
(orchestration layer), never silently.
"""
from __future__ import annotations

from app.models.enums import ActionTier
from app.models.schemas import ProposedAction

# Authoritative action-type -> tier table. This is intentionally exhaustive and
# fails closed: any action_type not listed here is treated as Tier B (requires
# human approval) rather than silently allowed, on the theory that an unknown
# action is more dangerous than an over-cautious one.
_TIER_A_AUTONOMOUS: set[str] = {
    "save_evidence",
    "create_incident",
    "create_task",
    "update_incident_status",
    "notify_shift",
    "schedule_recheck",
    "attach_evidence",
    "add_evidence",
    "set_follow_up_deadline",
    "generate_handover",
    "assign_severity",  # Section 1: "assigning severity" is a non-physical, digital action
    "attach_sop_reference",
    "record_no_procedure_found",
}

_TIER_B_APPROVAL_REQUIRED: set[str] = {
    "advise_process_change",
    "advise_operations_change",
    "external_escalation",
    "modify_critical_configuration",
    "recommend_operational_action",
}

# Tier C is enumerated for documentation, audit-logging, and testing purposes
# ONLY. There is deliberately no executor function anywhere in this codebase
# that takes any of these action_types and does something with them.
_TIER_C_FORBIDDEN: set[str] = {
    "modify_chemical_dosing",
    "control_pump",
    "control_valve",
    "bypass_safety_control",
    "invent_regulatory_decision",
    "resolve_incident_without_evidence",
}


class SafetyGovernor:
    """Intercepts every ProposedAction and classifies it before anything is
    allowed to execute. See Agent 8 in the master build directive."""

    def classify(self, action: ProposedAction) -> ActionTier:
        action_type = action.action_type
        if action_type in _TIER_C_FORBIDDEN:
            return ActionTier.TIER_C_FORBIDDEN
        if action_type in _TIER_A_AUTONOMOUS:
            return ActionTier.TIER_A_AUTONOMOUS
        if action_type in _TIER_B_APPROVAL_REQUIRED:
            return ActionTier.TIER_B_APPROVAL_REQUIRED
        # Fail closed: unknown action types are never auto-approved.
        return ActionTier.TIER_B_APPROVAL_REQUIRED

    def is_executable_autonomously(self, action: ProposedAction) -> bool:
        return self.classify(action) is ActionTier.TIER_A_AUTONOMOUS

    def is_forbidden(self, action: ProposedAction) -> bool:
        return self.classify(action) is ActionTier.TIER_C_FORBIDDEN


class ForbiddenActionError(Exception):
    """Raised if any code path ever attempts to execute a Tier C action.
    This should be unreachable in normal operation — its only job is to be a
    loud failure if someone adds an executor for a Tier C action_type by mistake."""


def assert_not_tier_c(action: ProposedAction, governor: SafetyGovernor) -> None:
    if governor.is_forbidden(action):
        raise ForbiddenActionError(
            f"Refusing to execute forbidden (Tier C) action_type={action.action_type!r} "
            f"for incident={action.incident_id!r}. This is a structural guarantee, not a "
            f"bypassable check — see docs/THREAT_MODEL.md."
        )
