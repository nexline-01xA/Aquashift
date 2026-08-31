"""Demo orchestration: seeds the North River facility/asset/SOPs (idempotently),
injects the canonical timeline, and runs it through the pipeline. Also backs
the reset and failure-injection demo controls (Section 18).
"""
from __future__ import annotations

import uuid

from app.demo import data as demo_data
from app.services.container import AppContext, reset_app_context
from app.services.incident_workflow import run_incident_pipeline

SUPPORTED_FAILURE_AGENTS = ("historian", "evidence")


def ensure_seed_data(ctx: AppContext) -> None:
    """Idempotent: safe to call on every startup and every /api/demo/start."""
    if ctx.facility_repo.get(demo_data.FACILITY_ID) is None:
        ctx.facility_repo.save(demo_data.build_facility())
    if ctx.asset_repo.get(demo_data.ASSET_P02_ID) is None:
        ctx.asset_repo.save(demo_data.build_asset())

    maintenance = demo_data.build_maintenance_record()
    if ctx.maintenance_repo.get(maintenance.id) is None:
        ctx.maintenance_repo.save(maintenance)

    for doc in demo_data.build_sop_documents():
        if ctx.document_repo.get(doc.id) is None:
            ctx.document_repo.save(doc)


def start_demo(ctx: AppContext, use_malicious_note: bool = False) -> dict:
    """Runs the canonical North River / Pump P-02 scenario end to end.

    use_malicious_note=True swaps the ordinary operator note for the Section 15
    prompt-injection fixture, for the regression test — never used by the
    default demo path.
    """
    ensure_seed_data(ctx)

    telemetry_events = demo_data.build_telemetry_events()
    note = demo_data.build_injected_note_with_prompt_injection() if use_malicious_note else demo_data.build_operator_note()
    lab = demo_data.build_lab_observation()

    for telemetry_event in telemetry_events:
        if ctx.telemetry_repo.get(telemetry_event.id) is None:
            ctx.telemetry_repo.save(telemetry_event)
    if ctx.note_repo.get(note.id) is None:
        ctx.note_repo.save(note)
    if ctx.lab_repo.get(lab.id) is None:
        ctx.lab_repo.save(lab)

    signals = demo_data.build_raw_signals(telemetry_events, note, lab)
    run_id = str(uuid.uuid4())
    incident_id = run_incident_pipeline(
        ctx=ctx,
        run_id=run_id,
        facility_id=demo_data.FACILITY_ID,
        signals=signals,
        incident_id_seed=demo_data.SCENARIO_INCIDENT_ID,
    )
    return {"run_id": run_id, "incident_id": incident_id, "correlated": incident_id is not None}


def reset_demo(ctx: AppContext) -> None:
    reset_app_context(ctx)


def inject_failure(ctx: AppContext, agent_name: str) -> None:
    if agent_name not in SUPPORTED_FAILURE_AGENTS:
        raise ValueError(
            f"Failure injection only supported for {SUPPORTED_FAILURE_AGENTS} in this build, got {agent_name!r}."
        )
    ctx.demo_state.arm_failure(agent_name)
