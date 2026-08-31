"""Evidence Agent — GOOGLE_ADK_GEMINI implementation.

Gemini classifies each already-supplied signal/historical match as direct
observation, hypothesis, contradiction, or corroboration, and assigns a
confidence. It cannot introduce a new evidence item — every source_id in its
output is checked against the exact set of ids it was given, and the claim
text is always taken from the original record, never from the model.
"""
from __future__ import annotations

from app.agents.gemini.schemas import GeminiEvidenceRawOutput
from app.agents.types import EvidenceInput, EvidenceOutput, NormalizedEvidenceItem
from app.integrations.gemini_adk.adk_runner import GeminiOutputValidationError, run_structured_agent
from app.integrations.gemini_adk.prompts import SAFETY_PREAMBLE, build_prompt
from app.models.enums import ExecutionProvider
from app.config import get_settings

_INSTRUCTION = (
    SAFETY_PREAMBLE
    + """

TASK: You are the Evidence component. For each item below, classify it as exactly one of:
  - direct_observation: a first-hand sensor/lab/personnel reading of what is currently happening
  - hypothesis: a possible explanation or inference, not itself a direct reading
  - contradiction: conflicts with another item in the list
  - corroboration: independently supports another item in the list
Assign a confidence 0.0-1.0 reflecting how much this item, on its own, supports the presence of a real \
anomaly. Reference each item using its exact id as given. Do not add items that are not in the list. Set \
contradictions_found=true only if you classified at least one item as "contradiction"."""
)


class GeminiEvidenceAgent:
    name = "evidence"
    provider = ExecutionProvider.GOOGLE_ADK_GEMINI

    def __init__(self) -> None:
        self.model = get_settings().gemini_model
        self.last_model_metadata: dict = {}

    def run(self, input: EvidenceInput) -> EvidenceOutput:
        by_id: dict[str, tuple[str, str]] = {}
        for signal in input.signals:
            by_id[signal.id] = (signal.source_type, signal.summary)
        for match in input.historian_matches:
            by_id[match.source_id] = (match.source_type, match.summary)

        if not by_id:
            return EvidenceOutput(items=[], contradictions_found=False, rationale="No signals or historical matches to evaluate.")

        block = "\n".join(f"- id={sid} source_type={t} claim={c!r}" for sid, (t, c) in by_id.items())
        prompt = build_prompt({"SIGNALS AND HISTORICAL MATCHES": block})

        raw, meta = run_structured_agent(
            agent_name="evidence",
            instruction=_INSTRUCTION,
            user_content=prompt,
            output_schema=GeminiEvidenceRawOutput,
        )
        self.last_model_metadata = meta

        items: list[NormalizedEvidenceItem] = []
        for raw_item in raw.items:
            if raw_item.source_id not in by_id:
                raise GeminiOutputValidationError(
                    f"evidence: model referenced source_id {raw_item.source_id!r} not present in supplied data"
                )
            source_type, claim = by_id[raw_item.source_id]
            items.append(
                NormalizedEvidenceItem(
                    source_type=source_type,
                    source_id=raw_item.source_id,
                    claim=claim,
                    is_observation=raw_item.classification in ("direct_observation", "corroboration"),
                    confidence=raw_item.confidence,
                )
            )

        return EvidenceOutput(items=items, contradictions_found=raw.contradictions_found, rationale=raw.rationale)
