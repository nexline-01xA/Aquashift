"""Typed input/output contracts for every agent in the fleet.

Every agent takes a typed Input and returns a typed Output — no free-form
dicts crossing agent boundaries. This is what makes the LOCAL_DETERMINISTIC ->
GOOGLE_ADK_GEMINI swap (see app/models/enums.py:ExecutionProvider) a matter of
implementing the same contract with a model call instead of rules, rather than
a rewrite of orchestration or the API layer.
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import SeverityBand


class RawSignal(BaseModel):
    """A projection of a TelemetryEvent/OperatorNote/MaintenanceRecord/LabObservation
    into the common shape Sentinel/Evidence need. Built by the demo/ingestion
    layer from the real persisted records — never fabricated by an agent."""

    id: str
    source_type: str  # "telemetry" | "operator_note" | "maintenance" | "lab"
    asset_id: str | None
    observed_at: datetime
    summary: str
    numeric_value: float | None = None
    threshold: float | None = None
    conclusive: bool | None = None  # only meaningful for source_type == "lab"


# ---------------------------------------------------------------------------
# Sentinel
# ---------------------------------------------------------------------------


class IncidentCandidate(BaseModel):
    asset_id: str
    matched_signal_ids: list[str]
    rationale: str
    window_seconds: int


class SentinelInput(BaseModel):
    facility_id: str
    signals: list[RawSignal]
    correlation_window_seconds: int = 900
    min_corroborating_sources: int = 3


class SentinelOutput(BaseModel):
    correlated: bool
    candidate: IncidentCandidate | None
    rationale: str


# ---------------------------------------------------------------------------
# Historian
# ---------------------------------------------------------------------------


class HistorianInput(BaseModel):
    facility_id: str
    asset_id: str
    exclude_incident_id: str | None = None


class HistorianMatch(BaseModel):
    source_type: str  # "maintenance" | "prior_incident"
    source_id: str
    summary: str
    observed_at: datetime


class HistorianOutput(BaseModel):
    matches: list[HistorianMatch]
    rationale: str


# ---------------------------------------------------------------------------
# Evidence
# ---------------------------------------------------------------------------


class EvidenceInput(BaseModel):
    incident_id: str
    signals: list[RawSignal]
    historian_matches: list[HistorianMatch]


class NormalizedEvidenceItem(BaseModel):
    source_type: str
    source_id: str
    claim: str
    is_observation: bool
    confidence: float = Field(ge=0.0, le=1.0)


class EvidenceOutput(BaseModel):
    items: list[NormalizedEvidenceItem]
    contradictions_found: bool
    rationale: str


# ---------------------------------------------------------------------------
# Procedure
# ---------------------------------------------------------------------------


class ProcedureInput(BaseModel):
    asset_type: str
    keywords: list[str]


class ProcedureMatch(BaseModel):
    document_id: str
    title: str
    revision: str
    section: str
    page: int | None
    excerpt: str


class ProcedureOutput(BaseModel):
    found: bool
    match: ProcedureMatch | None
    message: str


# ---------------------------------------------------------------------------
# Risk
# ---------------------------------------------------------------------------


class RiskInput(BaseModel):
    evidence_items: list[NormalizedEvidenceItem]
    historian_matches: list[HistorianMatch]
    asset_criticality: str
    procedure_found: bool


class RiskOutput(BaseModel):
    severity: SeverityBand
    score: int = Field(ge=0, le=100)
    confidence: float = Field(ge=0.0, le=1.0)
    uncertainty_statement: str
    contributing_factors: list[str]


# ---------------------------------------------------------------------------
# Coordinator
# ---------------------------------------------------------------------------


class CoordinatorInput(BaseModel):
    incident_id: str
    asset_id: str
    severity: SeverityBand


class CoordinatorProposal(BaseModel):
    action_type: str
    payload: dict
    rationale: str


class CoordinatorOutput(BaseModel):
    proposals: list[CoordinatorProposal]


# ---------------------------------------------------------------------------
# Handover
# ---------------------------------------------------------------------------


class HandoverInput(BaseModel):
    incident_id: str
    asset_tag: str
    evidence_items: list[NormalizedEvidenceItem]
    historian_matches: list[HistorianMatch]
    procedure_match: ProcedureMatch | None
    risk: RiskOutput
    task_titles: list[str]
    outstanding_approvals: list[str]


class HandoverOutput(BaseModel):
    what_changed: str
    evidence_considered: list[str]
    what_was_ruled_out: list[str]
    unresolved: list[str]
    sop_references: list[str]
    must_verify: list[str]
    confidence_statement: str
