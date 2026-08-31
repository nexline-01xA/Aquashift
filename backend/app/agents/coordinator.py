"""Coordinator Agent — Section 4, Agent 6.

Proposes legitimate digital actions. It does NOT decide what's allowed to
execute — every proposal it emits is a ProposedAction-shaped payload that the
Safety Governor classifies. The Coordinator itself has no notion of "tier."
"""
from __future__ import annotations

from app.agents.types import CoordinatorInput, CoordinatorOutput, CoordinatorProposal
from app.models.enums import ExecutionProvider, SeverityBand

_ELEVATED_SEVERITIES = {SeverityBand.MEDIUM_HIGH, SeverityBand.HIGH, SeverityBand.CRITICAL}


class CoordinatorAgent:
    name = "coordinator"
    provider = ExecutionProvider.LOCAL_DETERMINISTIC

    def run(self, input: CoordinatorInput) -> CoordinatorOutput:
        proposals = [
            CoordinatorProposal(
                action_type="create_task",
                payload={
                    "title": f"Investigate correlated signals on {input.asset_id}",
                    "description": (
                        f"Incident {input.incident_id}: multiple weak signals correlated on "
                        f"{input.asset_id}. Confirm root cause and close out or escalate."
                    ),
                    "owner_ref": "maintenance-team",
                    "deadline_hours": 8,
                },
                rationale="Correlated signals warrant a bounded investigation task before shift change.",
            ),
            CoordinatorProposal(
                action_type="schedule_recheck",
                payload={"recheck_in_minutes": 30},
                rationale="Re-evaluate telemetry shortly to confirm whether the trend continues.",
            ),
            CoordinatorProposal(
                action_type="notify_shift",
                payload={
                    "message": f"Incident {input.incident_id} open on {input.asset_id}, "
                    f"severity {input.severity.value}."
                },
                rationale="Incoming shift must know about this before the handover is finalized.",
            ),
        ]

        if input.severity in _ELEVATED_SEVERITIES:
            proposals.append(
                CoordinatorProposal(
                    action_type="recommend_operational_action",
                    payload={
                        "recommendation": (
                            f"Consider a controlled flow reduction on {input.asset_id} pending "
                            f"manual inspection."
                        ),
                        "requires_operations_review": True,
                    },
                    rationale=(
                        "Severity crosses the threshold where an operational change might be "
                        "warranted. This is advisory only -- AQUA//SHIFT does not and cannot issue "
                        "this to plant equipment; it requires explicit human sign-off."
                    ),
                )
            )

        return CoordinatorOutput(proposals=proposals)
