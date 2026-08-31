"""Sentinel Agent — GOOGLE_ADK_GEMINI implementation.

Gemini reasons over the raw weak signals and returns a structured correlation
assessment. It does NOT create the incident — app/services/incident_workflow.py
does that deterministically, exactly as it does for the LOCAL_DETERMINISTIC
provider, from the SentinelOutput this class returns. This class's only job
is to produce that SentinelOutput safely: reject any signal ID or asset the
model didn't actually receive, rather than trusting it.
"""
from __future__ import annotations

from app.agents.gemini.schemas import GeminiSentinelRawOutput
from app.agents.types import IncidentCandidate, SentinelInput, SentinelOutput
from app.integrations.gemini_adk.adk_runner import GeminiOutputValidationError, run_structured_agent
from app.integrations.gemini_adk.prompts import SAFETY_PREAMBLE, build_prompt
from app.models.enums import ExecutionProvider
from app.config import get_settings

_INSTRUCTION = (
    SAFETY_PREAMBLE
    + """

TASK: You are the Sentinel component. You are given operational signals (telemetry, operator notes, \
maintenance records, lab observations) from the current shift for one facility. Individually, none of \
these signals has crossed its own configured alert threshold — that has already been checked upstream. \
Your job is ONLY to judge whether, taken together, enough independent signal sources corroborate each \
other around the same asset to justify opening an investigation. A single signal, or multiple signals of \
the same type (e.g. two telemetry readings), is NOT sufficient on its own — you need signals from at \
least a few genuinely different source types pointing at the same asset.

If you find such a correlation, set candidate_detected=true, affected_asset to that asset's id EXACTLY as \
given in the data, correlated_signal_ids to the exact ids of the specific signals that support your \
judgment (only ids that literally appear in the data), and a concise rationale. If not, set \
candidate_detected=false and explain briefly why in rationale."""
)


class GeminiSentinelAgent:
    name = "sentinel"
    provider = ExecutionProvider.GOOGLE_ADK_GEMINI

    def __init__(self) -> None:
        self.model = get_settings().gemini_model
        self.last_model_metadata: dict = {}

    def run(self, input: SentinelInput) -> SentinelOutput:
        valid_signal_ids = {s.id for s in input.signals}
        valid_asset_ids = {s.asset_id for s in input.signals if s.asset_id}

        signals_block = "\n".join(
            f"- id={s.id} source_type={s.source_type} asset_id={s.asset_id} "
            f"observed_at={s.observed_at.isoformat()} summary={s.summary!r}"
            for s in input.signals
        ) or "(no signals)"
        prompt = build_prompt({"CURRENT SHIFT SIGNALS": signals_block})

        raw, meta = run_structured_agent(
            agent_name="sentinel",
            instruction=_INSTRUCTION,
            user_content=prompt,
            output_schema=GeminiSentinelRawOutput,
        )
        self.last_model_metadata = meta

        if not raw.candidate_detected:
            return SentinelOutput(correlated=False, candidate=None, rationale=raw.rationale)

        matched_ids = [sid for sid in raw.correlated_signal_ids if sid in valid_signal_ids]
        if not matched_ids:
            raise GeminiOutputValidationError(
                "sentinel: model claimed a candidate but cited no signal ids present in the supplied data"
            )
        if raw.affected_asset not in valid_asset_ids:
            raise GeminiOutputValidationError(
                f"sentinel: model referenced asset {raw.affected_asset!r} not present in supplied signals"
            )

        candidate = IncidentCandidate(
            asset_id=raw.affected_asset,
            matched_signal_ids=matched_ids,
            rationale=raw.rationale,
            window_seconds=input.correlation_window_seconds,
        )
        return SentinelOutput(correlated=True, candidate=candidate, rationale=raw.rationale)
