"""AQUA//SHIFT FastAPI application — Section 5 of the phase-4 directive.

Run locally with:  uvicorn app.main:app --reload --port 8000
Swagger UI at:      http://127.0.0.1:8000/docs
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.demo import data as demo_data
from app.demo import playback as demo_playback
from app.demo import service as demo_service
from app.models.enums import ApprovalState, ExecutionProvider
from app.services.container import AppContext, create_app_context
from app.services.incident_workflow import record_audit_event


class DemoStartRequest(BaseModel):
    use_malicious_note: bool = False
    pace_seconds: float = demo_playback.DEFAULT_PACE_SECONDS


class InjectFailureRequest(BaseModel):
    agent: str = "historian"


def create_app(db_path: str | None = None, provider: ExecutionProvider | None = None) -> FastAPI:
    resolved_db_path = db_path or os.environ.get("AQUASHIFT_DB_PATH", "./data/aquashift_local.db")

    app = FastAPI(
        title="AQUA//SHIFT",
        version="0.2.0-google-adk-gemini",
        description="Execution provider is configurable via AQUASHIFT_EXECUTION_PROVIDER — see GET /health.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],  # local dev only — tighten/replace before any real deployment
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # If GOOGLE_ADK_GEMINI is selected but misconfigured, this raises
    # GeminiConfigurationError here — at startup, loudly — rather than the
    # app coming up and silently behaving like LOCAL_DETERMINISTIC while
    # GET /health claims otherwise.
    ctx = create_app_context(resolved_db_path, provider=provider)
    demo_service.ensure_seed_data(ctx)
    app.state.ctx = ctx

    def get_ctx() -> AppContext:
        return app.state.ctx

    # ------------------------------------------------------------------ health

    @app.get("/health")
    def health():
        c = get_ctx()
        facility_seeded = c.facility_repo.get(demo_data.FACILITY_ID) is not None
        body = {
            "status": "ok",
            "execution_provider": c.execution_provider.value,
            "db_path": c.db.db_path,
            "facility_seeded": facility_seeded,
        }
        if c.execution_provider is ExecutionProvider.GOOGLE_ADK_GEMINI:
            body["gemini_model"] = getattr(c.sentinel, "model", None)
        return body

    # --------------------------------------------------------------- facility

    @app.get("/api/facility")
    def get_facility():
        c = get_ctx()
        facility = c.facility_repo.get(demo_data.FACILITY_ID)
        assets = c.asset_repo.list()
        return {"facility": facility, "assets": assets}

    # ----------------------------------------------------------------- events

    @app.get("/api/events")
    def list_events():
        c = get_ctx()
        events: list[dict] = []
        for t in c.telemetry_repo.list():
            events.append(
                {
                    "event_type": "telemetry",
                    "id": t.id,
                    "asset_id": t.asset_id,
                    "observed_at": t.observed_at,
                    "summary": f"{t.metric} = {t.value}{t.unit} (threshold {t.threshold}{t.unit})",
                    "raw": t.model_dump(mode="json"),
                }
            )
        for n in c.note_repo.list():
            events.append(
                {
                    "event_type": "operator_note",
                    "id": n.id,
                    "asset_id": n.asset_id,
                    "observed_at": n.observed_at,
                    "summary": n.text,
                    "raw": n.model_dump(mode="json"),
                }
            )
        for m in c.maintenance_repo.list():
            events.append(
                {
                    "event_type": "maintenance",
                    "id": m.id,
                    "asset_id": m.asset_id,
                    "observed_at": m.observed_at,
                    "summary": m.summary,
                    "raw": m.model_dump(mode="json"),
                }
            )
        for lab in c.lab_repo.list():
            events.append(
                {
                    "event_type": "lab",
                    "id": lab.id,
                    "asset_id": lab.asset_id,
                    "observed_at": lab.observed_at,
                    "summary": f"{lab.parameter}: {lab.value}",
                    "raw": lab.model_dump(mode="json"),
                }
            )
        events.sort(key=lambda e: e["observed_at"])
        return events

    # -------------------------------------------------------------- incidents

    @app.get("/api/incidents")
    def list_incidents():
        return get_ctx().incident_repo.list()

    @app.get("/api/incidents/{incident_id}")
    def get_incident(incident_id: str):
        incident = get_ctx().incident_repo.get(incident_id)
        if incident is None:
            raise HTTPException(status_code=404, detail="incident not found")
        return incident

    @app.get("/api/incidents/{incident_id}/evidence")
    def get_incident_evidence(incident_id: str):
        c = get_ctx()
        if c.incident_repo.get(incident_id) is None:
            raise HTTPException(status_code=404, detail="incident not found")
        return c.evidence_repo.list(predicate=lambda e: e.incident_id == incident_id)

    @app.get("/api/incidents/{incident_id}/procedure")
    def get_incident_procedure(incident_id: str):
        """Structured SOP provenance (document, title, revision, section,
        page, excerpt) exactly as retrieved by the Procedure Agent — never a
        reconstruction from an audit-log sentence."""
        c = get_ctx()
        if c.incident_repo.get(incident_id) is None:
            raise HTTPException(status_code=404, detail="incident not found")
        refs = c.procedure_reference_repo.list(predicate=lambda r: r.incident_id == incident_id)
        if not refs:
            raise HTTPException(status_code=404, detail="Procedure Agent has not run yet for this incident")
        return sorted(refs, key=lambda r: r.recorded_at)[-1]

    @app.get("/api/incidents/{incident_id}/risk")
    def get_incident_risk(incident_id: str):
        """Structured risk output: score, severity, confidence, uncertainty
        statement, and every named contributing factor."""
        c = get_ctx()
        if c.incident_repo.get(incident_id) is None:
            raise HTTPException(status_code=404, detail="incident not found")
        assessments = c.risk_assessment_repo.list(predicate=lambda r: r.incident_id == incident_id)
        if not assessments:
            raise HTTPException(status_code=404, detail="Risk Agent has not run yet for this incident")
        return sorted(assessments, key=lambda r: r.recorded_at)[-1]

    # ------------------------------------------------------------------ tasks

    @app.get("/api/tasks")
    def list_tasks(incident_id: str | None = None):
        c = get_ctx()
        if incident_id:
            return c.task_repo.list(predicate=lambda t: t.incident_id == incident_id)
        return c.task_repo.list()

    # --------------------------------------------------------------- handover

    @app.get("/api/handover")
    def list_handovers(incident_id: str | None = None):
        c = get_ctx()
        predicate = (lambda h: h.incident_id == incident_id) if incident_id else None
        handovers = c.handover_repo.list(predicate=predicate)
        return sorted(handovers, key=lambda h: h.generated_at, reverse=True)

    # ------------------------------------------------------------------ agents

    @app.get("/api/agents")
    def list_agents(incident_id: str | None = None):
        c = get_ctx()
        predicate = (lambda e: e.incident_id == incident_id) if incident_id else None
        executions = sorted(c.agent_execution_repo.list(predicate=predicate), key=lambda e: e.started_at)
        latest_status_by_agent: dict[str, str] = {}
        for execution in executions:
            latest_status_by_agent[execution.agent_name] = execution.status
        return {"executions": executions, "fleet_status": latest_status_by_agent}

    # ------------------------------------------------------------------- audit

    @app.get("/api/audit")
    def list_audit(incident_id: str | None = None):
        c = get_ctx()
        predicate = (lambda a: a.incident_id == incident_id) if incident_id else None
        return sorted(c.audit_repo.list(predicate=predicate), key=lambda a: a.occurred_at)

    # -------------------------------------------------------------------- demo

    @app.post("/api/demo/start")
    def start_demo(payload: DemoStartRequest = DemoStartRequest()):
        """Returns almost immediately with a run_id. The real, persisted
        pipeline runs progressively in a background thread — poll
        GET /api/demo/status/{run_id} (or the existing incident/agent/event
        endpoints) to watch it unfold. pace_seconds=0 (used by tests) runs the
        identical code path with no artificial delay."""
        c = get_ctx()
        run_id = demo_playback.start_progressive_demo(
            c, use_malicious_note=payload.use_malicious_note, pace_seconds=payload.pace_seconds
        )
        return {"run_id": run_id, "status": "started"}

    @app.get("/api/demo/status/{run_id}")
    def get_demo_status(run_id: str):
        c = get_ctx()
        run = c.demo_run_repo.get(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="demo run not found")
        return run

    @app.post("/api/demo/reset")
    def reset_demo():
        c = get_ctx()
        demo_service.reset_demo(c)
        demo_service.ensure_seed_data(c)  # reseed facility/asset/SOPs so GET /api/facility still works post-reset
        return {"status": "reset"}

    @app.post("/api/demo/inject-failure")
    def inject_failure(payload: InjectFailureRequest = InjectFailureRequest()):
        c = get_ctx()
        try:
            demo_service.inject_failure(c, payload.agent)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"armed_failures": c.demo_state.armed()}

    # -------------------------------------------------------------- approvals

    @app.get("/api/approvals")
    def list_approvals(incident_id: str | None = None, state: str | None = None):
        c = get_ctx()

        def _matches(a) -> bool:
            if incident_id and a.incident_id != incident_id:
                return False
            if state and a.state.value != state:
                return False
            return True

        return sorted(c.approval_repo.list(predicate=_matches), key=lambda a: a.requested_at)

    @app.post("/api/approvals/{approval_id}/approve")
    def approve_action(approval_id: str):
        c = get_ctx()
        approval = c.approval_repo.get(approval_id)
        if approval is None:
            raise HTTPException(status_code=404, detail="approval not found")
        if approval.state != ApprovalState.PENDING:
            raise HTTPException(status_code=409, detail=f"approval already {approval.state.value}")
        action = c.proposed_action_repo.get(approval.proposed_action_id)
        if action is None:
            raise HTTPException(status_code=500, detail="underlying proposed action record is missing")

        def _executor(a):
            return {"ref": a.id, "note": "Tier B action approved by human operator and logged."}

        tool_exec = c.orchestrator.execute_proposed_action(action, _executor, force_execute=True)
        approval = approval.model_copy(
            update={
                "state": ApprovalState.APPROVED,
                "decided_at": datetime.now(timezone.utc),
                "decided_by_ref": "human-operator-synthetic",
            }
        )
        c.approval_repo.save(approval)
        record_audit_event(
            c,
            "approval.decided",
            approval.incident_id,
            "human-operator",
            f"{action.action_type} approved and executed.",
            tier=action.tier,
        )
        return {"approval": approval, "tool_execution": tool_exec}

    @app.post("/api/approvals/{approval_id}/reject")
    def reject_action(approval_id: str):
        c = get_ctx()
        approval = c.approval_repo.get(approval_id)
        if approval is None:
            raise HTTPException(status_code=404, detail="approval not found")
        if approval.state != ApprovalState.PENDING:
            raise HTTPException(status_code=409, detail=f"approval already {approval.state.value}")
        action = c.proposed_action_repo.get(approval.proposed_action_id)
        approval = approval.model_copy(
            update={
                "state": ApprovalState.REJECTED,
                "decided_at": datetime.now(timezone.utc),
                "decided_by_ref": "human-operator-synthetic",
            }
        )
        c.approval_repo.save(approval)
        record_audit_event(
            c,
            "approval.decided",
            approval.incident_id,
            "human-operator",
            f"{action.action_type if action else approval.proposed_action_id} rejected; not executed.",
            tier=approval.tier,
        )
        return {"approval": approval}

    return app


app = create_app()
