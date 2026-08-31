"""Raw structured-output schemas Gemini is asked to produce, per agent.

These are deliberately NOT the same classes as the final typed outputs in
app/agents/types.py. Each Gemini agent validates and cross-references a raw
response against real, supplied data (rejecting fabricated IDs) before
constructing the trusted final output. Mixing the two together would make it
too easy to accidentally trust unvalidated model output as if it were
already-checked application data.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class GeminiSentinelRawOutput(BaseModel):
    candidate_detected: bool
    affected_asset: str | None = None
    correlated_signal_ids: list[str] = Field(default_factory=list)
    rationale: str
    confidence: float = Field(ge=0.0, le=1.0)


class GeminiHistorianRawMatch(BaseModel):
    source_id: str
    relevance_explanation: str


class GeminiHistorianRawOutput(BaseModel):
    ranked_matches: list[GeminiHistorianRawMatch] = Field(default_factory=list)
    rationale: str


class GeminiEvidenceRawItem(BaseModel):
    source_id: str
    classification: Literal["direct_observation", "hypothesis", "contradiction", "corroboration"]
    confidence: float = Field(ge=0.0, le=1.0)


class GeminiEvidenceRawOutput(BaseModel):
    items: list[GeminiEvidenceRawItem] = Field(default_factory=list)
    contradictions_found: bool
    rationale: str


class GeminiProcedureRawOutput(BaseModel):
    selected_chunk_id: str | None = None  # None == "no candidate qualifies"
    explanation: str


class GeminiRiskRawOutput(BaseModel):
    uncertainty_explanation: str
    escalation_rationale: str


ALLOWED_COORDINATOR_ACTION_TYPES = {
    "create_task",
    "schedule_recheck",
    "notify_shift",
    "recommend_operational_action",
}


class GeminiCoordinatorRawProposal(BaseModel):
    action_type: Literal["create_task", "schedule_recheck", "notify_shift", "recommend_operational_action"]
    payload: dict = Field(default_factory=dict)
    rationale: str


class GeminiCoordinatorRawOutput(BaseModel):
    proposals: list[GeminiCoordinatorRawProposal] = Field(default_factory=list)


class GeminiHandoverRawOutput(BaseModel):
    what_changed: str
    evidence_considered: list[str] = Field(default_factory=list)
    what_was_ruled_out: list[str] = Field(default_factory=list)
    unresolved: list[str] = Field(default_factory=list)
    sop_references: list[str] = Field(default_factory=list)
    must_verify: list[str] = Field(default_factory=list)
    confidence_statement: str
