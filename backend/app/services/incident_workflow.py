"""Runs the full Sentinel -> Historian -> Evidence -> Procedure -> Risk ->
Coordinator -> SafetyGovernor -> Handover pipeline (Section 5 / Section 4 of
the build directive) against the SQLite-backed AppContext.

This is where the eight agents actually get composed into one workflow. Every
side-effecting step goes through orchestrator.execute_proposed_action, so
every create/update is idempotent and Safety-Governor-classified; every agent
call goes through orchestrator.run_agent_step, so every call is retried and
recorded.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Callable

from app.agents.types import (
    CoordinatorInput,
    EvidenceInput,
    HandoverInput,
    HistorianInput,
    ProcedureInput,
    RawSignal,
    RiskInput,
    SentinelInput,
)
from app.models.enums import IncidentStatus
from app.models.schemas import (
    ApprovalRequest,
    AuditEvent,
    Handover,
    Incident,
    IncidentEvidence,
    ProcedureReference,
    ProposedAction,
    RiskAssessment,
    Task,
)
from app.orchestration.orchestrator import ApprovalRequiredError
from app.repositories.idempotency_store import make_idempotency_key
from app.services.container import AppContext


def record_audit_event(
    ctx: AppContext,
    event_type: str,
    incident_id: str | None,
    actor: str,
    summary: str,
    tier=None,
    metadata: dict | None = None,
) -> AuditEvent:
    event = AuditEvent(
        event_type=event_type,
        incident_id=incident_id,
        actor=actor,
        summary=summary,
        tier=tier,
        metadata=metadata or {},
    )
    ctx.audit_repo.save(event)
    return event


def _maybe_inject_failure(ctx: AppContext, agent_name: str) -> None:
    if ctx.demo_state.consume_failure(agent_name):
        raise RuntimeError(f"Injected failure for demo (agent={agent_name})")


def _agent_meta(agent: object) -> dict:
    """Extracts provider/model observability metadata from any agent object,
    regardless of which provider built it. LOCAL_DETERMINISTIC agents have no
    `.model`, so it's simply None for them — the field exists to answer "was
    this call backed by Gemini, and which model" from the AgentExecution
    record alone, without inspecting application code."""
    provider = getattr(agent, "provider", None)
    return {
        "provider": provider.value if provider is not None else None,
        "model": getattr(agent, "model", None),
    }


def run_incident_pipeline(
    ctx: AppContext,
    run_id: str,
    facility_id: str,
    signals: list[RawSignal],
    incident_id_seed: str,
    pace: Callable[[str], None] | None = None,
) -> str | None:
    """Returns the incident id if one was created (or already existed from a
    prior idempotent run for this seed), or None if Sentinel found nothing
    correlatable.

    `pace`, if given, is called with a short step label immediately before
    each agent step runs (e.g. "sentinel", "historian"). It exists solely so
    DEMO MODE (app/demo/playback.py) can make the workflow visibly progress
    over several seconds instead of completing in milliseconds. Production
    behavior is unaffected: pace=None (the default) means zero delay and zero
    behavior change, which is exactly what every existing test exercises.
    """

    def _pace(step: str) -> None:
        if pace is not None:
            pace(step)

    create_key = make_idempotency_key(incident_id_seed, "create_incident")
    if ctx.idempotency_store.has_seen(create_key):
        existing_ref = ctx.idempotency_store.get_result_ref(create_key)
        record_audit_event(
            ctx,
            "demo.pipeline.deduplicated",
            existing_ref,
            "orchestrator",
            f"Pipeline already ran for seed={incident_id_seed}; returning existing incident "
            f"{existing_ref} without recomputation.",
        )
        return existing_ref

    _pace("sentinel")
    sentinel_input = SentinelInput(facility_id=facility_id, signals=signals)
    sentinel_output = ctx.orchestrator.run_agent_step(
        run_id=run_id,
        incident_id=None,
        agent_name="sentinel",
        step=lambda: ctx.sentinel.run(sentinel_input),
        **_agent_meta(ctx.sentinel),
    )
    record_audit_event(ctx, "sentinel.evaluated", None, "sentinel", sentinel_output.rationale)

    if not sentinel_output.correlated or sentinel_output.candidate is None:
        return None

    candidate = sentinel_output.candidate
    asset_id = candidate.asset_id

    # --- create incident (Tier A) -------------------------------------
    incident = Incident(
        id=str(uuid.uuid5(uuid.NAMESPACE_URL, incident_id_seed)),
        facility_id=facility_id,
        asset_id=asset_id,
        title=f"Correlated anomaly on asset {asset_id}",
        idempotency_key=create_key,
    )

    def _create_incident(action: ProposedAction) -> dict:
        ctx.incident_repo.save(incident)
        return {"ref": incident.id}

    create_action = ProposedAction(
        incident_id=incident.id,
        proposed_by_agent="sentinel",
        action_type="create_incident",
        payload={"asset_id": asset_id, "rationale": candidate.rationale},
        idempotency_key=create_key,
    )
    ctx.proposed_action_repo.save(create_action)
    tool_exec = ctx.orchestrator.execute_proposed_action(create_action, _create_incident)
    record_audit_event(
        ctx,
        "incident.candidate_created",
        incident.id,
        "safety_governor",
        f"create_incident classified {tool_exec.tier.value}; executed autonomously.",
        tier=tool_exec.tier,
    )

    incident = incident.transition_to(IncidentStatus.INVESTIGATING)
    ctx.incident_repo.save(incident)

    # --- historian -------------------------------------------------------
    _pace("historian")
    historian_input = HistorianInput(facility_id=facility_id, asset_id=asset_id, exclude_incident_id=incident.id)

    def _historian_step():
        _maybe_inject_failure(ctx, "historian")
        return ctx.historian.run(historian_input)

    historian_output = ctx.orchestrator.run_agent_step(
        run_id=run_id, incident_id=incident.id, agent_name="historian", step=_historian_step,
        **_agent_meta(ctx.historian),
    )
    record_audit_event(ctx, "historian.completed", incident.id, "historian", historian_output.rationale)

    # --- evidence ----------------------------------------------------------
    _pace("evidence")
    evidence_input = EvidenceInput(
        incident_id=incident.id, signals=signals, historian_matches=historian_output.matches
    )

    def _evidence_step():
        _maybe_inject_failure(ctx, "evidence")
        return ctx.evidence.run(evidence_input)

    evidence_output = ctx.orchestrator.run_agent_step(
        run_id=run_id, incident_id=incident.id, agent_name="evidence", step=_evidence_step,
        **_agent_meta(ctx.evidence),
    )
    record_audit_event(ctx, "evidence.correlated", incident.id, "evidence", evidence_output.rationale)

    for item in evidence_output.items:
        ev_key = make_idempotency_key(incident.id, "add_evidence", item.source_type, item.source_id)
        evidence_record = IncidentEvidence(
            incident_id=incident.id,
            source_type=item.source_type,
            source_id=item.source_id,
            claim=item.claim,
            is_observation=item.is_observation,
            confidence=item.confidence,
            added_by_agent="evidence",
        )

        def _add_evidence(action: ProposedAction, record: IncidentEvidence = evidence_record) -> dict:
            ctx.evidence_repo.save(record)
            inc = ctx.incident_repo.get(incident.id)
            inc = inc.model_copy(update={"evidence_ids": inc.evidence_ids + [record.id]})
            ctx.incident_repo.save(inc)
            return {"ref": record.id}

        add_action = ProposedAction(
            incident_id=incident.id,
            proposed_by_agent="evidence",
            action_type="add_evidence",
            payload=item.model_dump(),
            idempotency_key=ev_key,
        )
        ctx.proposed_action_repo.save(add_action)
        ctx.orchestrator.execute_proposed_action(add_action, _add_evidence)

    incident = ctx.incident_repo.get(incident.id)
    incident = incident.transition_to(IncidentStatus.CORRELATED)
    ctx.incident_repo.save(incident)

    # --- procedure ---------------------------------------------------------
    _pace("procedure")
    asset = ctx.asset_repo.get(asset_id)
    procedure_input = ProcedureInput(
        asset_type=asset.asset_type if asset else "pump",
        keywords=["vibration", "turbidity", "flow", "correlated"],
    )
    procedure_output = ctx.orchestrator.run_agent_step(
        run_id=run_id, incident_id=incident.id, agent_name="procedure", step=lambda: ctx.procedure.run(procedure_input),
        **_agent_meta(ctx.procedure),
    )
    if procedure_output.found and procedure_output.match is not None:
        attach_key = make_idempotency_key(incident.id, "attach_sop_reference")
        attach_action = ProposedAction(
            incident_id=incident.id,
            proposed_by_agent="procedure",
            action_type="attach_sop_reference",
            payload=procedure_output.match.model_dump(),
            idempotency_key=attach_key,
        )
        ctx.proposed_action_repo.save(attach_action)
        ctx.orchestrator.execute_proposed_action(
            attach_action, lambda action: {"ref": procedure_output.match.document_id}
        )
        ctx.procedure_reference_repo.save(
            ProcedureReference(
                incident_id=incident.id,
                found=True,
                document_id=procedure_output.match.document_id,
                title=procedure_output.match.title,
                revision=procedure_output.match.revision,
                section=procedure_output.match.section,
                page=procedure_output.match.page,
                excerpt=procedure_output.match.excerpt,
                message=procedure_output.message,
            )
        )
        record_audit_event(ctx, "procedure.retrieved", incident.id, "procedure", procedure_output.message)
    else:
        record_key = make_idempotency_key(incident.id, "record_no_procedure_found")
        record_action = ProposedAction(
            incident_id=incident.id,
            proposed_by_agent="procedure",
            action_type="record_no_procedure_found",
            payload={},
            idempotency_key=record_key,
        )
        ctx.proposed_action_repo.save(record_action)
        ctx.orchestrator.execute_proposed_action(record_action, lambda action: {"ref": "none"})
        ctx.procedure_reference_repo.save(
            ProcedureReference(incident_id=incident.id, found=False, message=procedure_output.message)
        )
        record_audit_event(ctx, "procedure.not_found", incident.id, "procedure", procedure_output.message)

    # --- risk ---------------------------------------------------------------
    _pace("risk")
    risk_input = RiskInput(
        evidence_items=evidence_output.items,
        historian_matches=historian_output.matches,
        asset_criticality=asset.criticality if asset else "medium",
        procedure_found=procedure_output.found,
    )
    risk_output = ctx.orchestrator.run_agent_step(
        run_id=run_id, incident_id=incident.id, agent_name="risk", step=lambda: ctx.risk.run(risk_input),
        **_agent_meta(ctx.risk),
    )

    severity_key = make_idempotency_key(incident.id, "assign_severity")

    def _assign_severity(action: ProposedAction) -> dict:
        inc = ctx.incident_repo.get(incident.id)
        inc = inc.model_copy(update={"severity": risk_output.severity, "confidence": risk_output.confidence})
        ctx.incident_repo.save(inc)
        return {"ref": incident.id}

    severity_action = ProposedAction(
        incident_id=incident.id,
        proposed_by_agent="risk",
        action_type="assign_severity",
        payload=risk_output.model_dump(),
        idempotency_key=severity_key,
    )
    ctx.proposed_action_repo.save(severity_action)
    ctx.orchestrator.execute_proposed_action(severity_action, _assign_severity)
    ctx.risk_assessment_repo.save(
        RiskAssessment(
            incident_id=incident.id,
            severity=risk_output.severity,
            score=risk_output.score,
            confidence=risk_output.confidence,
            uncertainty_statement=risk_output.uncertainty_statement,
            contributing_factors=risk_output.contributing_factors,
        )
    )
    record_audit_event(
        ctx,
        "risk.assessed",
        incident.id,
        "risk",
        risk_output.uncertainty_statement,
        metadata={
            "severity": risk_output.severity.value,
            "score": risk_output.score,
            "confidence": risk_output.confidence,
            "uncertainty_statement": risk_output.uncertainty_statement,
            "contributing_factors": risk_output.contributing_factors,
        },
    )

    incident = ctx.incident_repo.get(incident.id)
    incident = incident.transition_to(IncidentStatus.ACTION_PENDING)
    ctx.incident_repo.save(incident)

    # --- coordinator + safety governor --------------------------------------
    _pace("coordinator")
    coordinator_input = CoordinatorInput(incident_id=incident.id, asset_id=asset_id, severity=risk_output.severity)
    coordinator_output = ctx.orchestrator.run_agent_step(
        run_id=run_id,
        incident_id=incident.id,
        agent_name="coordinator",
        step=lambda: ctx.coordinator.run(coordinator_input),
        **_agent_meta(ctx.coordinator),
    )

    outstanding_approvals: list[str] = []
    for index, proposal in enumerate(coordinator_output.proposals):
        prop_key = make_idempotency_key(incident.id, proposal.action_type, str(index))
        action = ProposedAction(
            incident_id=incident.id,
            proposed_by_agent="coordinator",
            action_type=proposal.action_type,
            payload=proposal.payload,
            idempotency_key=prop_key,
        )
        ctx.proposed_action_repo.save(action)

        if proposal.action_type == "create_task":

            def _create_task(action: ProposedAction, payload: dict = proposal.payload) -> dict:
                task = Task(
                    incident_id=incident.id,
                    title=payload["title"],
                    description=payload["description"],
                    owner_ref=payload.get("owner_ref"),
                    deadline=datetime.now(timezone.utc) + timedelta(hours=payload.get("deadline_hours", 8)),
                    idempotency_key=action.idempotency_key,
                )
                ctx.task_repo.save(task)
                return {"ref": task.id, "title": task.title}

            try:
                ctx.orchestrator.execute_proposed_action(action, _create_task)
            except ApprovalRequiredError:  # pragma: no cover - create_task is Tier A by table
                pass
        else:
            try:
                ctx.orchestrator.execute_proposed_action(action, lambda a: {"ref": a.id})
            except ApprovalRequiredError as exc:
                approval = ApprovalRequest(
                    proposed_action_id=action.id,
                    incident_id=incident.id,
                    summary=proposal.rationale,
                    tier=exc.tier,
                )
                ctx.approval_repo.save(approval)
                outstanding_approvals.append(proposal.action_type)
                record_audit_event(
                    ctx,
                    "approval.requested",
                    incident.id,
                    "safety_governor",
                    f"{proposal.action_type} classified {exc.tier.value}; held for human approval.",
                    tier=exc.tier,
                    metadata={"approval_id": approval.id, "proposed_action_id": action.id},
                )

    tasks = ctx.task_repo.list(predicate=lambda t: t.incident_id == incident.id)
    task_titles = [t.title for t in tasks]

    incident = ctx.incident_repo.get(incident.id)
    incident = incident.transition_to(IncidentStatus.MONITORING)
    ctx.incident_repo.save(incident)

    # --- handover ------------------------------------------------------------
    _pace("handover")
    handover_input = HandoverInput(
        incident_id=incident.id,
        asset_tag=asset.tag if asset else asset_id,
        evidence_items=evidence_output.items,
        historian_matches=historian_output.matches,
        procedure_match=procedure_output.match,
        risk=risk_output,
        task_titles=task_titles,
        outstanding_approvals=outstanding_approvals,
    )
    handover_output = ctx.orchestrator.run_agent_step(
        run_id=run_id,
        incident_id=incident.id,
        agent_name="handover",
        step=lambda: ctx.handover.run(handover_input),
        **_agent_meta(ctx.handover),
    )

    handover_key = make_idempotency_key(incident.id, "generate_handover")

    def _generate_handover(action: ProposedAction) -> dict:
        ho = Handover(
            incident_id=incident.id,
            outgoing_shift_id="shift-synthetic-outgoing",
            what_changed=handover_output.what_changed,
            evidence_considered=handover_output.evidence_considered,
            what_was_ruled_out=handover_output.what_was_ruled_out,
            unresolved=handover_output.unresolved,
            task_ids=[t.id for t in tasks],
            sop_references=handover_output.sop_references,
            must_verify=handover_output.must_verify,
            confidence_statement=handover_output.confidence_statement,
        )
        ctx.handover_repo.save(ho)
        return {"ref": ho.id}

    handover_action = ProposedAction(
        incident_id=incident.id,
        proposed_by_agent="handover",
        action_type="generate_handover",
        payload={},
        idempotency_key=handover_key,
    )
    ctx.proposed_action_repo.save(handover_action)
    ctx.orchestrator.execute_proposed_action(handover_action, _generate_handover)
    record_audit_event(ctx, "handover.updated", incident.id, "handover", "Shift handover generated from live pipeline state.")

    incident = ctx.incident_repo.get(incident.id)
    incident = incident.transition_to(IncidentStatus.HANDOVER_REQUIRED)
    ctx.incident_repo.save(incident)

    return incident.id
