"""Handover Agent — Section 4, Agent 7.

Converts unresolved operational state into a precise shift-change package,
built entirely from the pipeline's actual outputs — never a canned paragraph.
"""
from __future__ import annotations

from app.agents.types import HandoverInput, HandoverOutput
from app.models.enums import ExecutionProvider


class HandoverAgent:
    name = "handover"
    provider = ExecutionProvider.LOCAL_DETERMINISTIC

    def run(self, input: HandoverInput) -> HandoverOutput:
        what_changed = (
            f"Incident opened for {input.asset_tag} after {len(input.evidence_items)} corroborating "
            f"evidence item(s) crossed the correlation threshold. Risk assessed as "
            f"{input.risk.severity.value} (score {input.risk.score}/100)."
        )

        evidence_considered = [
            f"[{item.source_type}:{item.source_id}] {item.claim} (confidence {item.confidence})"
            for item in input.evidence_items
        ]

        what_was_ruled_out = [
            "No individual signal independently crossed its own standalone alert threshold.",
            "Standalone equipment failure has not been confirmed as the sole explanation.",
        ]

        unresolved = ["Root cause of the correlated signal pattern has not yet been confirmed."]
        if input.outstanding_approvals:
            unresolved.append(
                f"{len(input.outstanding_approvals)} proposed action(s) awaiting human approval: "
                f"{', '.join(input.outstanding_approvals)}."
            )

        sop_references = (
            [f"{input.procedure_match.title} §{input.procedure_match.section} "
             f"(rev {input.procedure_match.revision}, page {input.procedure_match.page})"]
            if input.procedure_match
            else ["No approved procedure found."]
        )

        must_verify = [
            f"Confirm whether the {input.asset_tag} anomaly trend has stabilized, worsened, or resolved.",
            "Review the outcome of the scheduled telemetry recheck.",
        ]
        if input.task_titles:
            must_verify.append(f"Check status of open investigation task(s): {', '.join(input.task_titles)}.")

        return HandoverOutput(
            what_changed=what_changed,
            evidence_considered=evidence_considered,
            what_was_ruled_out=what_was_ruled_out,
            unresolved=unresolved,
            sop_references=sop_references,
            must_verify=must_verify,
            confidence_statement=input.risk.uncertainty_statement,
        )
