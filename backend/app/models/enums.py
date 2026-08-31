"""Enumerations for AQUA//SHIFT's deterministic domain model.

These are intentionally plain Python enums, not something an LLM decides at runtime.
State machines and safety tiers must be predictable and testable.
"""
from enum import Enum


class IncidentStatus(str, Enum):
    DETECTED = "DETECTED"
    INVESTIGATING = "INVESTIGATING"
    CORRELATED = "CORRELATED"
    ACTION_PENDING = "ACTION_PENDING"
    MONITORING = "MONITORING"
    HANDOVER_REQUIRED = "HANDOVER_REQUIRED"
    RESOLVED = "RESOLVED"


# Explicit legal transitions. Anything not listed here is rejected by
# Incident.transition_to(); there is no implicit "any state to any state" path.
INCIDENT_TRANSITIONS: dict[IncidentStatus, set[IncidentStatus]] = {
    IncidentStatus.DETECTED: {IncidentStatus.INVESTIGATING},
    IncidentStatus.INVESTIGATING: {IncidentStatus.CORRELATED, IncidentStatus.RESOLVED},
    IncidentStatus.CORRELATED: {IncidentStatus.ACTION_PENDING, IncidentStatus.RESOLVED},
    IncidentStatus.ACTION_PENDING: {IncidentStatus.MONITORING, IncidentStatus.RESOLVED},
    IncidentStatus.MONITORING: {IncidentStatus.HANDOVER_REQUIRED, IncidentStatus.RESOLVED},
    IncidentStatus.HANDOVER_REQUIRED: {IncidentStatus.RESOLVED, IncidentStatus.MONITORING},
    IncidentStatus.RESOLVED: set(),
}


class SeverityBand(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    MEDIUM_HIGH = "MEDIUM_HIGH"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ActionTier(str, Enum):
    """Safety Governor classification. See docs/THREAT_MODEL.md §5."""
    TIER_A_AUTONOMOUS = "TIER_A_AUTONOMOUS"
    TIER_B_APPROVAL_REQUIRED = "TIER_B_APPROVAL_REQUIRED"
    TIER_C_FORBIDDEN = "TIER_C_FORBIDDEN"


class ApprovalState(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class AgentName(str, Enum):
    SENTINEL = "sentinel"
    HISTORIAN = "historian"
    EVIDENCE = "evidence"
    PROCEDURE = "procedure"
    RISK = "risk"
    COORDINATOR = "coordinator"
    HANDOVER = "handover"
    SAFETY_GOVERNOR = "safety_governor"


class AgentExecutionStatus(str, Enum):
    IDLE = "idle"
    WORKING = "working"
    WAITING = "waiting"
    FAILED = "failed"
    RECOVERING = "recovering"
    COMPLETED = "completed"


class ToolExecutionStatus(str, Enum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    BLOCKED = "blocked"  # Tier C: never ran, blocked by Safety Governor


class ExecutionProvider(str, Enum):
    """Which backend actually ran an agent's reasoning step.

    LOCAL_DETERMINISTIC: rule-based simulation used in this build — no LLM call,
    no network call. This is what's running today. It exists so the demo is
    100% reproducible without cloud credentials, and so the interface contract
    (typed input -> typed output -> execution metadata) is proven before any
    model is plugged in.

    GOOGLE_ADK_GEMINI: reserved for the real Google ADK + Gemini-backed agent
    implementation. Not implemented in this build. Swapping to it should only
    require a new class satisfying the same Agent protocol in app/agents/ —
    no changes to orchestration, persistence, or the API layer.
    """
    LOCAL_DETERMINISTIC = "LOCAL_DETERMINISTIC"
    GOOGLE_ADK_GEMINI = "GOOGLE_ADK_GEMINI"


class EventType(str, Enum):
    TELEMETRY_RECEIVED = "telemetry.received"
    OPERATOR_NOTE_CREATED = "operator_note.created"
    MAINTENANCE_RECORD_CREATED = "maintenance_record.created"
    LAB_OBSERVATION_CREATED = "lab_observation.created"
    INCIDENT_CANDIDATE_CREATED = "incident.candidate_created"
    INCIDENT_INVESTIGATION_STARTED = "incident.investigation_started"
    EVIDENCE_CORRELATED = "evidence.correlated"
    RISK_ASSESSED = "risk.assessed"
    TASK_CREATED = "task.created"
    APPROVAL_REQUESTED = "approval.requested"
    HANDOVER_UPDATED = "handover.updated"
    INCIDENT_RESOLVED = "incident.resolved"
