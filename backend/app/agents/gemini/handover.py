"""Handover Agent — GOOGLE_ADK_GEMINI implementation.

This is the strongest genuine use case for Gemini in the fleet: synthesizing
a fluent, operator-facing narrative from real incident state. The prompt
supplies ONLY actual evidence, historical context, procedure references,
risk data, tasks, and outstanding approvals — Gemini is instructed to draw
exclusively from that. Unlike the other agents, there is no practical way to
mechanically verify that every sentence of free-form prose is grounded (that
would require a second model call to fact-check the first), so this is
documented here as the one place where grounding relies on prompting rather
than a structural ID check — see docs/GOOGLE_PROVIDER.md.
"""
from __future__ import annotations

from app.agents.gemini.schemas import GeminiHandoverRawOutput
from app.agents.types import HandoverInput, HandoverOutput
from app.integrations.gemini_adk.adk_runner import run_structured_agent
from app.integrations.gemini_adk.prompts import SAFETY_PREAMBLE, build_prompt
from app.models.enums import ExecutionProvider
from app.config import get_settings

_INSTRUCTION = (
    SAFETY_PREAMBLE
    + """

TASK: You are the Handover component. Write a precise, operational shift-handover package for the \
incoming operator, using ONLY the actual incident state supplied below. Do not add any fact, number, \
document reference, or claim that is not present in the supplied data. If something supplied is absent \
or empty (e.g. no procedure was found), say so plainly rather than inventing detail. Keep every field \
concrete and actionable — this is read by a human about to take over a live shift, not a summary for its \
own sake."""
)


class GeminiHandoverAgent:
    name = "handover"
    provider = ExecutionProvider.GOOGLE_ADK_GEMINI

    def __init__(self) -> None:
        self.model = get_settings().gemini_model
        self.last_model_metadata: dict = {}

    def run(self, input: HandoverInput) -> HandoverOutput:
        evidence_block = (
            "\n".join(
                f"- [{item.source_type}:{item.source_id}] {item.claim} (confidence {item.confidence})"
                for item in input.evidence_items
            )
            or "(none)"
        )
        historian_block = (
            "\n".join(f"- [{m.source_type}:{m.source_id}] {m.summary}" for m in input.historian_matches)
            or "(none)"
        )
        procedure_block = (
            f"{input.procedure_match.title} §{input.procedure_match.section} "
            f"(rev {input.procedure_match.revision}, page {input.procedure_match.page}): "
            f"{input.procedure_match.excerpt}"
            if input.procedure_match
            else "No approved procedure found."
        )
        risk_block = (
            f"severity={input.risk.severity.value} score={input.risk.score}/100 "
            f"confidence={input.risk.confidence} statement={input.risk.uncertainty_statement!r} "
            f"factors={input.risk.contributing_factors}"
        )
        tasks_block = ", ".join(input.task_titles) or "(none)"
        approvals_block = ", ".join(input.outstanding_approvals) or "(none)"

        prompt = build_prompt(
            {
                "ASSET": input.asset_tag,
                "EVIDENCE": evidence_block,
                "HISTORICAL CONTEXT": historian_block,
                "PROCEDURE": procedure_block,
                "RISK": risk_block,
                "OPEN TASKS": tasks_block,
                "OUTSTANDING APPROVALS": approvals_block,
            }
        )

        raw, meta = run_structured_agent(
            agent_name="handover",
            instruction=_INSTRUCTION,
            user_content=prompt,
            output_schema=GeminiHandoverRawOutput,
        )
        self.last_model_metadata = meta

        return HandoverOutput(
            what_changed=raw.what_changed,
            evidence_considered=raw.evidence_considered,
            what_was_ruled_out=raw.what_was_ruled_out,
            unresolved=raw.unresolved,
            sop_references=raw.sop_references,
            must_verify=raw.must_verify,
            confidence_statement=raw.confidence_statement,
        )
