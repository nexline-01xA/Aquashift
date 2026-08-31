"""Pydantic v2 schemas for AQUA//SHIFT's domain model.

All timestamps are timezone-aware UTC. All IDs are UUID4 strings unless they are
externally meaningful identifiers (e.g. asset tags), in which case that's noted.
Provenance fields are mandatory wherever an agent could plausibly hallucinate.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import (
    ActionTier,
    ApprovalState,
    IncidentStatus,
    SeverityBand,
)


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Facility(BaseModel):
    id: str = Field(default_factory=_uuid)
    name: str
    timezone: str = "UTC"
    is_synthetic_demo_data: bool = True


class Asset(BaseModel):
    id: str = Field(default_factory=_uuid)
    facility_id: str
    tag: str  # e.g. "P-02"
    asset_type: str  # e.g. "pump"
    criticality: Literal["low", "medium", "high", "critical"] = "medium"


class TelemetryEvent(BaseModel):
    id: str = Field(default_factory=_uuid)
    facility_id: str
    asset_id: str
    metric: str
    value: float
    unit: str
    threshold: float | None = None
    observed_at: datetime
    ingested_at: datetime = Field(default_factory=_now)
    is_synthetic_demo_data: bool = True


class OperatorNote(BaseModel):
    id: str = Field(default_factory=_uuid)
    facility_id: str
    asset_id: str | None = None
    author_ref: str  # synthetic operator identifier, never a real name in demo data
    text: str
    observed_at: datetime
    ingested_at: datetime = Field(default_factory=_now)
    is_synthetic_demo_data: bool = True


class MaintenanceRecord(BaseModel):
    id: str = Field(default_factory=_uuid)
    facility_id: str
    asset_id: str
    summary: str
    required_action: str | None = None
    observed_at: datetime
    ingested_at: datetime = Field(default_factory=_now)
    is_synthetic_demo_data: bool = True


class LabObservation(BaseModel):
    id: str = Field(default_factory=_uuid)
    facility_id: str
    asset_id: str | None = None
    parameter: str
    value: str
    conclusive: bool = False
    observed_at: datetime
    ingested_at: datetime = Field(default_factory=_now)
    is_synthetic_demo_data: bool = True


class DocumentChunk(BaseModel):
    id: str = Field(default_factory=_uuid)
    document_id: str
    section: str
    page: int | None = None
    text: str


class Document(BaseModel):
    id: str = Field(default_factory=_uuid)
    title: str
    facility_id: str | None = None
    asset_type: str | None = None
    revision: str
    effective_date: datetime
    chunks: list[DocumentChunk] = Field(default_factory=list)
    is_synthetic_demo_data: bool = True


class Shift(BaseModel):
    id: str = Field(default_factory=_uuid)
    facility_id: str
    operator_ref: str
    starts_at: datetime
    ends_at: datetime | None = None


class IncidentEvidence(BaseModel):
    id: str = Field(default_factory=_uuid)
    incident_id: str
    source_type: Literal["telemetry", "operator_note", "maintenance", "lab", "historical_incident", "sop"]
    source_id: str
    claim: str
    is_observation: bool  # False => flagged as hypothesis, not fact
    confidence: float = Field(ge=0.0, le=1.0)
    added_at: datetime = Field(default_factory=_now)
    added_by_agent: str


class Incident(BaseModel):
    id: str = Field(default_factory=_uuid)
    facility_id: str
    asset_id: str | None = None
    title: str
    status: IncidentStatus = IncidentStatus.DETECTED
    severity: SeverityBand | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    evidence_ids: list[str] = Field(default_factory=list)
    idempotency_key: str
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)
    resolved_at: datetime | None = None

    def transition_to(self, new_status: IncidentStatus) -> "Incident":
        from app.models.enums import INCIDENT_TRANSITIONS

        allowed = INCIDENT_TRANSITIONS.get(self.status, set())
        if new_status not in allowed:
            raise InvalidTransitionError(
                f"Illegal incident transition {self.status} -> {new_status}. "
                f"Allowed from {self.status}: {sorted(s.value for s in allowed)}"
            )
        updated = self.model_copy(
            update={
                "status": new_status,
                "updated_at": _now(),
                "resolved_at": _now() if new_status == IncidentStatus.RESOLVED else self.resolved_at,
            }
        )
        return updated


class InvalidTransitionError(Exception):
    pass


class AgentExecution(BaseModel):
    id: str = Field(default_factory=_uuid)
    run_id: str
    incident_id: str | None = None
    agent_name: str
    status: str
    started_at: datetime = Field(default_factory=_now)
    ended_at: datetime | None = None
    retry_count: int = 0
    latency_ms: int | None = None
    error_class: str | None = None
    rationale: str | None = None  # short, structured — never raw chain-of-thought
    provider: str | None = None  # "LOCAL_DETERMINISTIC" | "GOOGLE_ADK_GEMINI"
    model: str | None = None  # e.g. "gemini-2.5-flash" — only set for GOOGLE_ADK_GEMINI runs


class ProposedAction(BaseModel):
    """What an agent (typically Coordinator) wants to do. This is a *request*,
    never something with a code path of its own — the executor only acts on
    a Tier A action or an approved Tier B ApprovalRequest."""

    id: str = Field(default_factory=_uuid)
    incident_id: str
    proposed_by_agent: str
    action_type: str  # e.g. "create_task", "notify_shift", "advise_process_change"
    payload: dict = Field(default_factory=dict)
    idempotency_key: str
    tier: ActionTier | None = None  # set by SafetyGovernor.classify(), not by the agent


class ToolExecution(BaseModel):
    id: str = Field(default_factory=_uuid)
    proposed_action_id: str
    tool_name: str
    status: str
    tier: ActionTier
    started_at: datetime = Field(default_factory=_now)
    ended_at: datetime | None = None
    result: dict | None = None
    error_class: str | None = None


class Task(BaseModel):
    id: str = Field(default_factory=_uuid)
    incident_id: str
    title: str
    description: str
    owner_ref: str | None = None
    deadline: datetime | None = None
    status: Literal["open", "in_progress", "done", "cancelled"] = "open"
    created_at: datetime = Field(default_factory=_now)
    idempotency_key: str


class ApprovalRequest(BaseModel):
    id: str = Field(default_factory=_uuid)
    proposed_action_id: str
    incident_id: str
    summary: str
    tier: ActionTier
    state: ApprovalState = ApprovalState.PENDING
    requested_at: datetime = Field(default_factory=_now)
    decided_at: datetime | None = None
    decided_by_ref: str | None = None


class Handover(BaseModel):
    id: str = Field(default_factory=_uuid)
    incident_id: str
    outgoing_shift_id: str
    incoming_shift_id: str | None = None
    what_changed: str
    evidence_considered: list[str] = Field(default_factory=list)  # evidence IDs
    what_was_ruled_out: list[str] = Field(default_factory=list)
    unresolved: list[str] = Field(default_factory=list)
    task_ids: list[str] = Field(default_factory=list)
    sop_references: list[str] = Field(default_factory=list)  # document/section refs
    must_verify: list[str] = Field(default_factory=list)
    confidence_statement: str
    generated_at: datetime = Field(default_factory=_now)


class AuditEvent(BaseModel):
    id: str = Field(default_factory=_uuid)
    event_type: str
    incident_id: str | None = None
    actor: str  # agent name, "safety_governor", or a human ref
    summary: str
    tier: ActionTier | None = None
    occurred_at: datetime = Field(default_factory=_now)
    metadata: dict = Field(default_factory=dict)


class ProcedureReference(BaseModel):
    """Structured, queryable output of the Procedure Agent for one incident —
    exists so the frontend can render full SOP provenance (document, title,
    revision, section, page, excerpt) instead of reconstructing it from an
    audit-log sentence."""

    id: str = Field(default_factory=_uuid)
    incident_id: str
    found: bool
    document_id: str | None = None
    title: str | None = None
    revision: str | None = None
    section: str | None = None
    page: int | None = None
    excerpt: str | None = None
    message: str
    recorded_at: datetime = Field(default_factory=_now)


class RiskAssessment(BaseModel):
    """Structured, queryable output of the Risk Agent for one incident —
    exists so the frontend can render score/severity/confidence/uncertainty/
    contributing factors directly, instead of relying on audit metadata."""

    id: str = Field(default_factory=_uuid)
    incident_id: str
    severity: SeverityBand
    score: int = Field(ge=0, le=100)
    confidence: float = Field(ge=0.0, le=1.0)
    uncertainty_statement: str
    contributing_factors: list[str] = Field(default_factory=list)
    recorded_at: datetime = Field(default_factory=_now)


class DemoRun(BaseModel):
    """Tracks a progressive demo playback so the frontend can poll for
    incremental status instead of the pipeline completing before a single
    poll interval elapses. See app/demo/playback.py."""

    id: str  # the run_id, not a fresh UUID — set explicitly by the caller
    status: Literal["pending", "running", "completed", "failed"] = "pending"
    current_step: str | None = None
    steps_completed: list[str] = Field(default_factory=list)
    incident_id: str | None = None
    error: str | None = None
    started_at: datetime = Field(default_factory=_now)
    completed_at: datetime | None = None
