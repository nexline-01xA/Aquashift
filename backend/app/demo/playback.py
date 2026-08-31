"""Progressive demo playback.

This is the ONLY place in the codebase that sleeps for dramatic effect. The
production pipeline (app/services/incident_workflow.py) and every agent are
untouched — they still run at real speed with zero artificial delay whenever
`pace` is not supplied. This module supplies it, and only in DEMO mode.

POST /api/demo/start returns almost immediately with a run_id; this module
runs the actual, real, persisted pipeline in a background thread, sleeping a
configurable amount between visible steps so a judge watching the dashboard
sees events and agents appear one at a time instead of the whole incident
existing before the first poll interval elapses.
"""
from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime, timezone

from app.demo import data as demo_data
from app.demo.service import ensure_seed_data
from app.models.schemas import DemoRun
from app.services.container import AppContext
from app.services.incident_workflow import run_incident_pipeline

DEFAULT_PACE_SECONDS = 0.8


def _advance(ctx: AppContext, run_id: str, step_label: str, pace_seconds: float, sleep_first: bool = True) -> None:
    if sleep_first and pace_seconds > 0:
        time.sleep(pace_seconds)
    run = ctx.demo_run_repo.get(run_id)
    if run is None:
        return
    run = run.model_copy(update={"current_step": step_label, "steps_completed": run.steps_completed + [step_label]})
    ctx.demo_run_repo.save(run)


def _execute_progressive_demo(
    ctx: AppContext, run_id: str, use_malicious_note: bool, pace_seconds: float
) -> None:
    try:
        ensure_seed_data(ctx)

        telemetry_events = demo_data.build_telemetry_events()
        note = (
            demo_data.build_injected_note_with_prompt_injection()
            if use_malicious_note
            else demo_data.build_operator_note()
        )
        lab = demo_data.build_lab_observation()

        for telemetry_event in telemetry_events:
            if ctx.telemetry_repo.get(telemetry_event.id) is None:
                ctx.telemetry_repo.save(telemetry_event)
            _advance(ctx, run_id, f"event:telemetry:{telemetry_event.metric}", pace_seconds)

        if ctx.note_repo.get(note.id) is None:
            ctx.note_repo.save(note)
        _advance(ctx, run_id, "event:operator_note", pace_seconds)

        if ctx.lab_repo.get(lab.id) is None:
            ctx.lab_repo.save(lab)
        _advance(ctx, run_id, "event:lab_observation", pace_seconds)

        signals = demo_data.build_raw_signals(telemetry_events, note, lab)

        def pacer(step_label: str) -> None:
            _advance(ctx, run_id, f"agent:{step_label}", pace_seconds)

        incident_id = run_incident_pipeline(
            ctx=ctx,
            run_id=run_id,
            facility_id=demo_data.FACILITY_ID,
            signals=signals,
            incident_id_seed=demo_data.SCENARIO_INCIDENT_ID,
            pace=pacer,
        )

        final = ctx.demo_run_repo.get(run_id)
        if final is not None:
            final = final.model_copy(
                update={
                    "status": "completed",
                    "incident_id": incident_id,
                    "current_step": "done",
                    "completed_at": datetime.now(timezone.utc),
                }
            )
            ctx.demo_run_repo.save(final)
    except Exception as exc:  # noqa: BLE001 — this is a background thread; it must not crash silently
        run = ctx.demo_run_repo.get(run_id)
        if run is not None:
            run = run.model_copy(
                update={
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {exc}",
                    "completed_at": datetime.now(timezone.utc),
                }
            )
            ctx.demo_run_repo.save(run)


def start_progressive_demo(
    ctx: AppContext,
    use_malicious_note: bool = False,
    pace_seconds: float = DEFAULT_PACE_SECONDS,
) -> str:
    """Kicks off the real pipeline in a background thread and returns the
    run_id immediately. Poll GET /api/demo/status/{run_id} for progress.

    pace_seconds=0 runs the exact same code path with no artificial delay —
    used by the automated test suite so tests stay fast while still
    exercising the threaded/background code, not a separate synchronous copy
    of it.
    """
    run_id = str(uuid.uuid4())
    run = DemoRun(id=run_id, status="running", current_step="seeding")
    ctx.demo_run_repo.save(run)

    thread = threading.Thread(
        target=_execute_progressive_demo,
        args=(ctx, run_id, use_malicious_note, pace_seconds),
        daemon=True,
    )
    thread.start()
    return run_id
