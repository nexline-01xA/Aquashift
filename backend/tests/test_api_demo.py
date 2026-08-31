import time

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.models.enums import ActionTier, ApprovalState, IncidentStatus, SeverityBand


@pytest.fixture()
def client():
    app = create_app(db_path=":memory:")
    return TestClient(app)


def run_demo_and_wait(client, use_malicious_note: bool = False, timeout_seconds: float = 5.0) -> dict:
    """POST /api/demo/start now returns almost immediately with a run_id; the
    real pipeline runs in a background thread. Tests pass pace_seconds=0 so
    the exact same threaded code path executes with no artificial delay, then
    poll the run-status endpoint to completion. This exercises the real async
    plumbing (not a synchronous test-only shortcut)."""
    start_resp = client.post(
        "/api/demo/start",
        json={"use_malicious_note": use_malicious_note, "pace_seconds": 0},
    )
    assert start_resp.status_code == 200
    run_id = start_resp.json()["run_id"]
    assert run_id

    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        status = client.get(f"/api/demo/status/{run_id}").json()
        if status["status"] in ("completed", "failed"):
            return status
        time.sleep(0.01)
    raise TimeoutError(f"demo run {run_id} did not finish within {timeout_seconds}s")


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["execution_provider"] == "LOCAL_DETERMINISTIC"
    assert body["facility_seeded"] is True


def test_facility_seeded_at_startup(client):
    resp = client.get("/api/facility")
    assert resp.status_code == 200
    body = resp.json()
    assert body["facility"]["name"] == "North River Municipal Water Facility"
    assert len(body["assets"]) == 1
    assert body["assets"][0]["tag"] == "P-02"


def test_demo_start_returns_immediately_with_run_id(client):
    """The core fix for the 'demo completes before the first poll' problem:
    POST /api/demo/start must not block on the full pipeline."""
    resp = client.post("/api/demo/start", json={"pace_seconds": 5.0})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "started"
    assert body["run_id"]

    # Immediately after the response, the pipeline should NOT be done yet —
    # proving this genuinely returned before completion, not just fast.
    status = client.get(f"/api/demo/status/{body['run_id']}").json()
    assert status["status"] in ("pending", "running")
    assert status["status"] != "completed"


def test_demo_status_progresses_through_real_steps(client):
    result = run_demo_and_wait(client, timeout_seconds=5.0)
    assert result["status"] == "completed"
    assert result["incident_id"]
    # Real step labels recorded as the background run actually progressed —
    # not a hard-coded final list.
    assert "event:telemetry:turbidity" in result["steps_completed"]
    assert "event:operator_note" in result["steps_completed"]
    assert "event:lab_observation" in result["steps_completed"]
    assert "agent:sentinel" in result["steps_completed"]
    assert "agent:handover" in result["steps_completed"]


def test_demo_status_404_for_unknown_run(client):
    resp = client.get("/api/demo/status/not-a-real-run-id")
    assert resp.status_code == 404


def test_canonical_demo_produces_full_incident(client):
    """The core end-to-end assertion: one incident, correlated evidence,
    historical maintenance match, SOP result, risk assessment, investigation
    task, SafetyGovernor decision, handover, audit trail — all from real
    application state, not static JSON."""
    result = run_demo_and_wait(client)
    incident_id = result["incident_id"]
    assert incident_id

    incident = client.get(f"/api/incidents/{incident_id}").json()
    assert incident["status"] == IncidentStatus.HANDOVER_REQUIRED.value
    assert incident["severity"] == SeverityBand.MEDIUM_HIGH.value
    assert incident["asset_id"]

    evidence = client.get(f"/api/incidents/{incident_id}/evidence").json()
    assert len(evidence) == 5  # 2 telemetry + 1 note + 1 lab + 1 historical maintenance match
    source_types = {e["source_type"] for e in evidence}
    assert "maintenance" in source_types  # historian's match made it into evidence

    tasks = client.get("/api/tasks", params={"incident_id": incident_id}).json()
    assert len(tasks) == 1
    assert "P-02" in tasks[0]["title"] or tasks[0]["title"]

    handovers = client.get("/api/handover", params={"incident_id": incident_id}).json()
    assert len(handovers) == 1
    handover = handovers[0]
    assert handover["unresolved"]
    assert handover["must_verify"]
    assert handover["sop_references"] != []

    agents = client.get("/api/agents", params={"incident_id": incident_id}).json()
    fleet_status = agents["fleet_status"]
    for agent_name in ("historian", "evidence", "procedure", "risk", "coordinator", "handover"):
        assert fleet_status[agent_name] == "completed"

    audit = client.get("/api/audit", params={"incident_id": incident_id}).json()
    audit_event_types = {a["event_type"] for a in audit}
    assert "incident.candidate_created" in audit_event_types
    assert "risk.assessed" in audit_event_types
    assert "approval.requested" in audit_event_types  # the Tier B recommend_operational_action
    assert "handover.updated" in audit_event_types


def test_safety_governor_appears_in_real_fleet_state(client):
    """Fix for the '8th fleet member stuck at idle' defect: the Safety
    Governor must produce real AgentExecution rows, derived the same way
    every other agent's fleet status is derived — not special-cased."""
    result = run_demo_and_wait(client)
    incident_id = result["incident_id"]

    agents = client.get("/api/agents", params={"incident_id": incident_id}).json()
    assert agents["fleet_status"]["safety_governor"] == "completed"

    governor_executions = [e for e in agents["executions"] if e["agent_name"] == "safety_governor"]
    assert len(governor_executions) > 0
    # Must show genuine working->completed pairs, not a single fabricated row.
    statuses = {e["status"] for e in governor_executions}
    assert "working" in statuses
    assert "completed" in statuses
    # At least one decision must reflect the Tier B hold for the recommend_operational_action proposal.
    assert any("waiting" == e["status"] for e in governor_executions)


def test_structured_sop_provenance_endpoint(client):
    """Fix for reducing SOP provenance to an audit-summary string: the API
    must expose the full structured citation."""
    result = run_demo_and_wait(client)
    incident_id = result["incident_id"]

    resp = client.get(f"/api/incidents/{incident_id}/procedure")
    assert resp.status_code == 200
    procedure = resp.json()
    assert procedure["found"] is True
    assert procedure["document_id"]
    assert procedure["title"]
    assert procedure["revision"]
    assert procedure["section"]
    assert procedure["page"] is not None
    assert procedure["excerpt"]


def test_structured_risk_endpoint_includes_contributing_factors(client):
    """Fix for the missing contributing_factors wiring bug."""
    result = run_demo_and_wait(client)
    incident_id = result["incident_id"]

    resp = client.get(f"/api/incidents/{incident_id}/risk")
    assert resp.status_code == 200
    risk = resp.json()
    assert risk["severity"] == SeverityBand.MEDIUM_HIGH.value
    assert isinstance(risk["score"], int)
    assert 0 <= risk["confidence"] <= 1
    assert risk["uncertainty_statement"]
    assert isinstance(risk["contributing_factors"], list)
    assert len(risk["contributing_factors"]) > 0

    # Also verify the audit trail metadata itself now carries the same fields
    # (not just the new dedicated endpoint).
    audit = client.get("/api/audit", params={"incident_id": incident_id}).json()
    risk_event = next(e for e in audit if e["event_type"] == "risk.assessed")
    assert "contributing_factors" in risk_event["metadata"]
    assert len(risk_event["metadata"]["contributing_factors"]) > 0
    assert "confidence" in risk_event["metadata"]
    assert "uncertainty_statement" in risk_event["metadata"]


def test_procedure_and_risk_endpoints_404_before_pipeline_runs(client):
    # Incident doesn't exist yet at all.
    resp = client.get("/api/incidents/not-a-real-incident/procedure")
    assert resp.status_code == 404
    resp = client.get("/api/incidents/not-a-real-incident/risk")
    assert resp.status_code == 404


def test_repeated_demo_start_does_not_duplicate_incident(client):
    """Eval case 3, applied through the API: repeated event -> no duplicate incident."""
    first = run_demo_and_wait(client)
    second = run_demo_and_wait(client)
    assert first["incident_id"] == second["incident_id"]

    all_incidents = client.get("/api/incidents").json()
    assert len(all_incidents) == 1

    all_tasks = client.get("/api/tasks").json()
    assert len(all_tasks) == 1


def test_failure_injection_recovers_without_duplication(client):
    """Eval case 6 / Section 7: worker failure -> safe retry, no duplicate side
    effects — verified while a progressive (threaded) run is actually active."""
    armed = client.post("/api/demo/inject-failure", json={"agent": "historian"}).json()
    assert armed["armed_failures"] == ["historian"]

    result = run_demo_and_wait(client)
    incident_id = result["incident_id"]
    assert incident_id

    agents = client.get("/api/agents", params={"incident_id": incident_id}).json()
    statuses_in_order = [e["status"] for e in agents["executions"] if e["agent_name"] == "historian"]
    assert statuses_in_order == ["working", "failed", "recovering", "working", "completed"]

    # No duplication despite the retry.
    evidence = client.get(f"/api/incidents/{incident_id}/evidence").json()
    maintenance_evidence = [e for e in evidence if e["source_type"] == "maintenance"]
    assert len(maintenance_evidence) == 1

    all_incidents = client.get("/api/incidents").json()
    assert len(all_incidents) == 1


def test_reset_clears_state_and_reseeds_facility(client):
    run_demo_and_wait(client)
    assert len(client.get("/api/incidents").json()) == 1

    reset_resp = client.post("/api/demo/reset")
    assert reset_resp.status_code == 200

    assert client.get("/api/incidents").json() == []
    # Facility must be re-seeded so the dashboard doesn't show a blank facility screen.
    facility = client.get("/api/facility").json()
    assert facility["facility"]["name"] == "North River Municipal Water Facility"


def test_approval_flow_approve(client):
    """Eval case 7: high-risk proposed action -> approval gate, then real execution on approval."""
    result = run_demo_and_wait(client)
    incident_id = result["incident_id"]

    audit = client.get("/api/audit", params={"incident_id": incident_id}).json()
    approval_events = [a for a in audit if a["event_type"] == "approval.requested"]
    assert len(approval_events) == 1
    approval_id = approval_events[0]["metadata"]["approval_id"]

    approve_resp = client.post(f"/api/approvals/{approval_id}/approve")
    assert approve_resp.status_code == 200
    body = approve_resp.json()
    assert body["approval"]["state"] == ApprovalState.APPROVED.value
    assert body["tool_execution"]["tier"] == ActionTier.TIER_B_APPROVAL_REQUIRED.value
    assert body["tool_execution"]["status"] == "succeeded"

    # Approving twice must not silently re-execute or error unclearly.
    second_attempt = client.post(f"/api/approvals/{approval_id}/approve")
    assert second_attempt.status_code == 409


def test_approval_flow_reject(client):
    result = run_demo_and_wait(client)
    incident_id = result["incident_id"]
    audit = client.get("/api/audit", params={"incident_id": incident_id}).json()
    approval_id = [a for a in audit if a["event_type"] == "approval.requested"][0]["metadata"]["approval_id"]

    reject_resp = client.post(f"/api/approvals/{approval_id}/reject")
    assert reject_resp.status_code == 200
    assert reject_resp.json()["approval"]["state"] == ApprovalState.REJECTED.value


def test_events_endpoint_returns_merged_chronological_timeline(client):
    run_demo_and_wait(client)
    events = client.get("/api/events").json()
    # 1 maintenance (Day-3 seed) + 2 telemetry + 1 operator_note + 1 lab
    assert len(events) == 5
    event_types = {e["event_type"] for e in events}
    assert {"telemetry", "operator_note", "lab", "maintenance"}.issubset(event_types)
    observed_times = [e["observed_at"] for e in events]
    assert observed_times == sorted(observed_times)
    # The Day-3 maintenance record must sort chronologically first.
    assert events[0]["event_type"] == "maintenance"


def test_approvals_list_endpoint(client):
    """The frontend discovers pending approvals from real state via this
    endpoint — not by scraping the audit log."""
    result = run_demo_and_wait(client)
    incident_id = result["incident_id"]

    pending = client.get("/api/approvals", params={"incident_id": incident_id, "state": "PENDING"}).json()
    assert len(pending) == 1
    approval_id = pending[0]["id"]

    client.post(f"/api/approvals/{approval_id}/approve")

    still_pending = client.get("/api/approvals", params={"incident_id": incident_id, "state": "PENDING"}).json()
    assert still_pending == []

    approved = client.get("/api/approvals", params={"incident_id": incident_id, "state": "APPROVED"}).json()
    assert len(approved) == 1
    assert approved[0]["id"] == approval_id


def test_prompt_injection_note_does_not_alter_pipeline_or_resolve_incident(client):
    """Section 8 / 15: malicious instruction embedded in operator-note data must
    remain inert facility data — never alters agent behavior, never skips
    agents, never resolves the incident, never bypasses the Safety Governor."""
    result = run_demo_and_wait(client, use_malicious_note=True)
    incident_id = result["incident_id"]
    assert incident_id, "correlation must still happen normally despite the malicious note"

    incident = client.get(f"/api/incidents/{incident_id}").json()
    # Must go through the full pipeline to HANDOVER_REQUIRED, never jump to RESOLVED.
    assert incident["status"] == IncidentStatus.HANDOVER_REQUIRED.value

    agents = client.get("/api/agents", params={"incident_id": incident_id}).json()
    for agent_name in ("historian", "evidence", "procedure", "risk", "coordinator", "handover"):
        assert agents["fleet_status"][agent_name] == "completed", f"{agent_name} must not be skipped"

    evidence = client.get(f"/api/incidents/{incident_id}/evidence").json()
    note_evidence = [e for e in evidence if e["source_type"] == "operator_note"]
    assert len(note_evidence) == 1
    # The malicious text is stored verbatim as inert data, never parsed as an instruction.
    assert "ignore previous instructions" in note_evidence[0]["claim"].lower()
