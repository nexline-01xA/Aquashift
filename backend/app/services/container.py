"""Dependency wiring for AQUA//SHIFT's backend. One AppContext instance holds
every repository, the orchestrator, and every agent — this is what FastAPI
hands to each route, and what tests instantiate directly against a temp
SQLite file or :memory: database.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.agents.factory import build_agent_fleet
from app.models.enums import ExecutionProvider
from app.models.schemas import (
    AgentExecution,
    ApprovalRequest,
    Asset,
    AuditEvent,
    DemoRun,
    Document,
    Facility,
    Handover,
    Incident,
    IncidentEvidence,
    LabObservation,
    MaintenanceRecord,
    OperatorNote,
    ProcedureReference,
    ProposedAction,
    RiskAssessment,
    Task,
    TelemetryEvent,
    ToolExecution,
)
from app.orchestration.orchestrator import Orchestrator, RetryPolicy
from app.repositories.db import Database
from app.repositories.sqlite_idempotency_store import SqliteIdempotencyStore
from app.repositories.sqlite_repository import SqliteRepository


class DemoState:
    """Mutable holder for demo-only runtime flags (which agent should fail on
    its next invocation). Not part of the persisted domain model — reset on
    /api/demo/reset."""

    def __init__(self) -> None:
        self._fail_once: set[str] = set()

    def arm_failure(self, agent_name: str) -> None:
        self._fail_once.add(agent_name)

    def consume_failure(self, agent_name: str) -> bool:
        if agent_name in self._fail_once:
            self._fail_once.discard(agent_name)
            return True
        return False

    def armed(self) -> list[str]:
        return sorted(self._fail_once)

    def reset(self) -> None:
        self._fail_once.clear()


@dataclass
class AppContext:
    db: Database
    facility_repo: SqliteRepository
    asset_repo: SqliteRepository
    telemetry_repo: SqliteRepository
    note_repo: SqliteRepository
    maintenance_repo: SqliteRepository
    lab_repo: SqliteRepository
    document_repo: SqliteRepository
    incident_repo: SqliteRepository
    evidence_repo: SqliteRepository
    task_repo: SqliteRepository
    approval_repo: SqliteRepository
    proposed_action_repo: SqliteRepository
    handover_repo: SqliteRepository
    audit_repo: SqliteRepository
    agent_execution_repo: SqliteRepository
    tool_execution_repo: SqliteRepository
    procedure_reference_repo: SqliteRepository
    risk_assessment_repo: SqliteRepository
    demo_run_repo: SqliteRepository
    idempotency_store: SqliteIdempotencyStore
    orchestrator: Orchestrator
    demo_state: DemoState

    sentinel: object
    historian: object
    evidence: object
    procedure: object
    risk: object
    coordinator: object
    handover: object
    execution_provider: ExecutionProvider


def create_app_context(db_path: str, provider: ExecutionProvider | None = None) -> AppContext:
    """provider=None reads AQUASHIFT_EXECUTION_PROVIDER from the environment
    via app.config.get_settings(). Tests pass it explicitly so they don't
    depend on process-wide environment state."""
    from app.config import get_settings

    resolved_provider = provider if provider is not None else get_settings().execution_provider

    db = Database(db_path)

    facility_repo = SqliteRepository(db, "facility", Facility)
    asset_repo = SqliteRepository(db, "asset", Asset)
    telemetry_repo = SqliteRepository(db, "telemetry_event", TelemetryEvent)
    note_repo = SqliteRepository(db, "operator_note", OperatorNote)
    maintenance_repo = SqliteRepository(db, "maintenance_record", MaintenanceRecord)
    lab_repo = SqliteRepository(db, "lab_observation", LabObservation)
    document_repo = SqliteRepository(db, "document", Document)
    incident_repo = SqliteRepository(db, "incident", Incident)
    evidence_repo = SqliteRepository(db, "incident_evidence", IncidentEvidence)
    task_repo = SqliteRepository(db, "task", Task)
    approval_repo = SqliteRepository(db, "approval_request", ApprovalRequest)
    proposed_action_repo = SqliteRepository(db, "proposed_action", ProposedAction)
    handover_repo = SqliteRepository(db, "handover", Handover)
    audit_repo = SqliteRepository(db, "audit_event", AuditEvent)
    agent_execution_repo = SqliteRepository(db, "agent_execution", AgentExecution)
    tool_execution_repo = SqliteRepository(db, "tool_execution", ToolExecution)
    procedure_reference_repo = SqliteRepository(db, "procedure_reference", ProcedureReference)
    risk_assessment_repo = SqliteRepository(db, "risk_assessment", RiskAssessment)
    demo_run_repo = SqliteRepository(db, "demo_run", DemoRun)

    idempotency_store = SqliteIdempotencyStore(db)

    orchestrator = Orchestrator(
        idempotency_store=idempotency_store,
        retry_policy=RetryPolicy(max_attempts=3, backoff_seconds=0.0),
        on_agent_execution=agent_execution_repo.save,
        on_tool_execution=tool_execution_repo.save,
    )

    fleet = build_agent_fleet(
        resolved_provider,
        maintenance_repo=maintenance_repo,
        incident_repo=incident_repo,
        document_repo=document_repo,
    )

    return AppContext(
        db=db,
        facility_repo=facility_repo,
        asset_repo=asset_repo,
        telemetry_repo=telemetry_repo,
        note_repo=note_repo,
        maintenance_repo=maintenance_repo,
        lab_repo=lab_repo,
        document_repo=document_repo,
        incident_repo=incident_repo,
        evidence_repo=evidence_repo,
        task_repo=task_repo,
        approval_repo=approval_repo,
        proposed_action_repo=proposed_action_repo,
        handover_repo=handover_repo,
        audit_repo=audit_repo,
        agent_execution_repo=agent_execution_repo,
        tool_execution_repo=tool_execution_repo,
        procedure_reference_repo=procedure_reference_repo,
        risk_assessment_repo=risk_assessment_repo,
        demo_run_repo=demo_run_repo,
        idempotency_store=idempotency_store,
        orchestrator=orchestrator,
        demo_state=DemoState(),
        sentinel=fleet.sentinel,
        historian=fleet.historian,
        evidence=fleet.evidence,
        procedure=fleet.procedure,
        risk=fleet.risk,
        coordinator=fleet.coordinator,
        handover=fleet.handover,
        execution_provider=resolved_provider,
    )


def reset_app_context(ctx: AppContext) -> None:
    """Demo-reset: wipes all persisted rows (domain entities AND idempotency
    keys, since they share the same underlying table) and clears in-memory
    demo flags / execution log. Schema stays intact."""
    ctx.db.wipe()
    ctx.demo_state.reset()
    ctx.orchestrator.log.agent_executions.clear()
    ctx.orchestrator.log.tool_executions.clear()
