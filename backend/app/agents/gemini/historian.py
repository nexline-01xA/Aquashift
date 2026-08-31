"""Historian Agent — GOOGLE_ADK_GEMINI implementation.

Retrieval is 100% deterministic: this class delegates to the exact same
app.agents.historian.HistorianAgent used by LOCAL_DETERMINISTIC to query the
real repositories. Gemini is only shown that already-retrieved candidate set
and asked to rank/explain relevance — it cannot invent a historical record,
because every id it's allowed to reference is checked against the candidate
set the deterministic query actually returned.
"""
from __future__ import annotations

from app.agents.gemini.schemas import GeminiHistorianRawOutput
from app.agents.historian import HistorianAgent as DeterministicHistorianAgent
from app.agents.types import HistorianInput, HistorianMatch, HistorianOutput
from app.integrations.gemini_adk.adk_runner import GeminiOutputValidationError, run_structured_agent
from app.integrations.gemini_adk.prompts import SAFETY_PREAMBLE, build_prompt
from app.models.enums import ExecutionProvider
from app.repositories.sqlite_repository import SqliteRepository
from app.config import get_settings

_INSTRUCTION = (
    SAFETY_PREAMBLE
    + """

TASK: You are the Historian component. A deterministic database query has ALREADY retrieved the candidate \
historical records below — you cannot see or query anything beyond what's listed. Your job is only to \
rank these candidates by relevance to the current investigation and briefly explain why each one matters \
(or doesn't). Reference each candidate using its exact source_id as given. Do not invent a record, and do \
not reference a source_id that isn't in the list below."""
)


class GeminiHistorianAgent:
    name = "historian"
    provider = ExecutionProvider.GOOGLE_ADK_GEMINI

    def __init__(self, maintenance_repo: SqliteRepository, incident_repo: SqliteRepository) -> None:
        self._deterministic = DeterministicHistorianAgent(
            maintenance_repo=maintenance_repo, incident_repo=incident_repo
        )
        self.model = get_settings().gemini_model
        self.last_model_metadata: dict = {}

    def run(self, input: HistorianInput) -> HistorianOutput:
        candidates = self._deterministic.run(input)
        if not candidates.matches:
            # Nothing retrieved — Gemini has nothing to rank and must not invent
            # anything, so there is no reason to call it at all.
            return candidates

        by_id = {m.source_id: m for m in candidates.matches}
        candidates_block = "\n".join(
            f"- source_id={m.source_id} source_type={m.source_type} "
            f"observed_at={m.observed_at.isoformat()} summary={m.summary!r}"
            for m in candidates.matches
        )
        prompt = build_prompt({"CANDIDATE HISTORICAL RECORDS (already retrieved deterministically)": candidates_block})

        raw, meta = run_structured_agent(
            agent_name="historian",
            instruction=_INSTRUCTION,
            user_content=prompt,
            output_schema=GeminiHistorianRawOutput,
        )
        self.last_model_metadata = meta

        selected: list[HistorianMatch] = []
        for ranked in raw.ranked_matches:
            if ranked.source_id not in by_id:
                raise GeminiOutputValidationError(
                    f"historian: model referenced source_id {ranked.source_id!r} not in the retrieved candidate set"
                )
            original = by_id[ranked.source_id]
            selected.append(
                HistorianMatch(
                    source_type=original.source_type,
                    source_id=original.source_id,
                    summary=f"{original.summary} — {ranked.relevance_explanation}",
                    observed_at=original.observed_at,
                )
            )

        return HistorianOutput(matches=selected or candidates.matches, rationale=raw.rationale)
