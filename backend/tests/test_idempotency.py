from app.models.schemas import ProposedAction
from app.orchestration.orchestrator import MaxRetriesExceeded, Orchestrator, RetryPolicy
from app.repositories.idempotency_store import InMemoryIdempotencyStore, make_idempotency_key


def make_orchestrator(max_attempts: int = 3) -> Orchestrator:
    return Orchestrator(
        idempotency_store=InMemoryIdempotencyStore(),
        retry_policy=RetryPolicy(max_attempts=max_attempts, backoff_seconds=0.0),
    )


def test_repeated_event_does_not_create_duplicate_incident():
    """Eval case 3: repeated event -> no duplicate incident."""
    orch = make_orchestrator()
    calls = {"count": 0}

    def create_incident(action: ProposedAction) -> dict:
        calls["count"] += 1
        return {"ref": f"incident-{calls['count']}"}

    key = make_idempotency_key("evt-123", "create_incident")
    action = ProposedAction(
        incident_id="inc-pending",
        proposed_by_agent="coordinator",
        action_type="create_incident",
        idempotency_key=key,
    )

    first = orch.execute_proposed_action(action, create_incident)
    # Simulate the same event being redelivered (e.g. Pub/Sub at-least-once delivery).
    second = orch.execute_proposed_action(action, create_incident)

    assert calls["count"] == 1, "executor should only actually run once"
    assert first.result["ref"] == "incident-1"
    assert second.result.get("deduplicated") is True


def test_worker_failure_then_recovery_no_duplicate_side_effects():
    """Eval case 6 / Section 6 failure-recovery demo: worker fails, orchestrator
    retries safely, no duplicate task created, workflow completes."""
    orch = make_orchestrator(max_attempts=3)
    state = {"attempts": 0}

    def flaky_historian_step():
        state["attempts"] += 1
        if state["attempts"] < 2:
            raise RuntimeError("simulated worker failure")
        return {"historical_context": "Pump P-02 vibration noted 3 days prior"}

    result = orch.run_agent_step(
        run_id="run-1", incident_id="inc-1", agent_name="historian", step=flaky_historian_step
    )
    assert result["historical_context"].startswith("Pump P-02")
    assert state["attempts"] == 2

    statuses = [e.status for e in orch.log.agent_executions]
    assert "failed" in statuses
    assert "recovering" in statuses
    assert statuses[-1] == "completed"


def test_permanent_failure_raises_after_max_attempts():
    orch = make_orchestrator(max_attempts=2)

    def always_fails():
        raise RuntimeError("permanently broken")

    try:
        orch.run_agent_step(run_id="run-2", incident_id="inc-2", agent_name="evidence", step=always_fails)
        assert False, "expected MaxRetriesExceeded"
    except MaxRetriesExceeded:
        pass

    failed_count = sum(1 for e in orch.log.agent_executions if e.status == "failed")
    assert failed_count == 2  # one per attempt, both failed
