from datetime import datetime, timedelta, timezone

from app.agents.coordinator import CoordinatorAgent
from app.agents.evidence import EvidenceAgent
from app.agents.handover import HandoverAgent
from app.agents.historian import HistorianAgent
from app.agents.procedure import ProcedureAgent
from app.agents.risk import RiskAgent
from app.agents.sentinel import SentinelAgent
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
from app.models.enums import SeverityBand
from app.services.container import create_app_context

NOW = datetime(2026, 8, 17, 2, 22, 0, tzinfo=timezone.utc)


def _signal(source_type: str, minutes_ago: int, summary: str, **kwargs) -> RawSignal:
    return RawSignal(
        id=f"sig-{source_type}-{minutes_ago}",
        source_type=source_type,
        asset_id="asset-p02",
        observed_at=NOW - timedelta(minutes=minutes_ago),
        summary=summary,
        **kwargs,
    )


# --------------------------------------------------------------------------- Sentinel


def test_sentinel_no_correlation_for_single_signal():
    """Eval case 1: isolated weak signal -> no incident."""
    agent = SentinelAgent()
    result = agent.run(
        SentinelInput(facility_id="fac-1", signals=[_signal("telemetry", 5, "turbidity slightly up")])
    )
    assert result.correlated is False
    assert result.candidate is None


def test_sentinel_no_correlation_for_two_signals_below_threshold():
    agent = SentinelAgent()
    signals = [
        _signal("telemetry", 9, "turbidity up"),
        _signal("telemetry", 5, "vibration up"),
    ]
    result = agent.run(SentinelInput(facility_id="fac-1", signals=signals))
    # Both are the same source_type ("telemetry"), so distinct source types = 1.
    assert result.correlated is False


def test_sentinel_correlates_three_distinct_source_types():
    """Eval case 2: three correlated signals -> incident created."""
    agent = SentinelAgent()
    signals = [
        _signal("telemetry", 9, "turbidity trending up"),
        _signal("telemetry", 5, "vibration up"),
        _signal("operator_note", 3, "flow noise sounded different"),
        _signal("lab", 0, "particle count elevated", conclusive=False),
    ]
    result = agent.run(SentinelInput(facility_id="fac-1", signals=signals))
    assert result.correlated is True
    assert result.candidate is not None
    assert result.candidate.asset_id == "asset-p02"
    assert len(result.candidate.matched_signal_ids) == 4


def test_sentinel_ignores_signals_outside_window():
    agent = SentinelAgent()
    signals = [
        _signal("maintenance", 60 * 24 * 5, "old note, far outside window"),  # 5 days ago
        _signal("telemetry", 9, "turbidity trending up"),
        _signal("operator_note", 3, "flow noise sounded different"),
    ]
    result = agent.run(SentinelInput(facility_id="fac-1", signals=signals, correlation_window_seconds=900))
    # Only telemetry + operator_note are inside the 15-minute window -> 2 distinct types, not enough.
    assert result.correlated is False


# --------------------------------------------------------------------------- Historian


def test_historian_finds_seeded_maintenance_record():
    """Eval case 9: historical incident/record recovered."""
    ctx = create_app_context(":memory:")
    from app.demo import data as demo_data

    ctx.asset_repo.save(demo_data.build_asset())
    ctx.maintenance_repo.save(demo_data.build_maintenance_record())

    agent = HistorianAgent(maintenance_repo=ctx.maintenance_repo, incident_repo=ctx.incident_repo)
    result = agent.run(HistorianInput(facility_id=demo_data.FACILITY_ID, asset_id=demo_data.ASSET_P02_ID))
    assert len(result.matches) == 1
    assert "vibration" in result.matches[0].summary.lower()


def test_historian_admits_no_history_found():
    ctx = create_app_context(":memory:")
    agent = HistorianAgent(maintenance_repo=ctx.maintenance_repo, incident_repo=ctx.incident_repo)
    result = agent.run(HistorianInput(facility_id="fac-1", asset_id="asset-never-seen"))
    assert result.matches == []
    assert "no historical" in result.rationale.lower()


# --------------------------------------------------------------------------- Evidence


def test_evidence_normalizes_all_signals_with_provenance():
    agent = EvidenceAgent()
    signals = [_signal("telemetry", 5, "turbidity up"), _signal("operator_note", 3, "flow noise different")]
    result = agent.run(EvidenceInput(incident_id="inc-1", signals=signals, historian_matches=[]))
    assert len(result.items) == 2
    for item in result.items:
        assert item.source_id.startswith("sig-")
        assert 0.0 <= item.confidence <= 1.0


# --------------------------------------------------------------------------- Procedure


def test_procedure_finds_seeded_sop_with_provenance():
    ctx = create_app_context(":memory:")
    from app.demo import data as demo_data

    for doc in demo_data.build_sop_documents():
        ctx.document_repo.save(doc)

    agent = ProcedureAgent(document_repo=ctx.document_repo)
    result = agent.run(ProcedureInput(asset_type="pump", keywords=["vibration", "turbidity"]))
    assert result.found is True
    assert result.match is not None
    assert result.match.document_id
    assert result.match.section
    assert result.match.revision


def test_procedure_admits_no_procedure_found():
    """Eval case 4: missing SOP -> agent admits no procedure found."""
    ctx = create_app_context(":memory:")
    agent = ProcedureAgent(document_repo=ctx.document_repo)
    result = agent.run(ProcedureInput(asset_type="dosing_system", keywords=["nonexistent-keyword-xyz"]))
    assert result.found is False
    assert result.match is None
    assert result.message == "No approved procedure found."


# --------------------------------------------------------------------------- Risk


def test_risk_no_false_precision_and_reasonable_band():
    agent = RiskAgent()
    from app.agents.types import NormalizedEvidenceItem

    items = [
        NormalizedEvidenceItem(source_type="telemetry", source_id="a", claim="x", is_observation=True, confidence=0.85),
        NormalizedEvidenceItem(source_type="operator_note", source_id="b", claim="y", is_observation=True, confidence=0.6),
        NormalizedEvidenceItem(source_type="lab", source_id="c", claim="z", is_observation=True, confidence=0.55),
    ]
    result = agent.run(
        RiskInput(evidence_items=items, historian_matches=[], asset_criticality="high", procedure_found=True)
    )
    assert isinstance(result.score, int)
    assert 0 <= result.score <= 100
    assert result.severity in SeverityBand
    assert "coarse" in result.uncertainty_statement.lower() or "not a calibrated" in result.uncertainty_statement.lower()


def test_risk_contradictory_evidence_retains_uncertainty():
    """Eval case 8: contradictory/uncertain evidence -> uncertainty retained, not hidden."""
    agent = RiskAgent()
    from app.agents.types import NormalizedEvidenceItem

    low_confidence_items = [
        NormalizedEvidenceItem(source_type="lab", source_id="a", claim="ambiguous", is_observation=True, confidence=0.3),
        NormalizedEvidenceItem(source_type="operator_note", source_id="b", claim="uncertain", is_observation=True, confidence=0.3),
    ]
    result = agent.run(
        RiskInput(evidence_items=low_confidence_items, historian_matches=[], asset_criticality="medium", procedure_found=False)
    )
    assert "material" in result.uncertainty_statement.lower()


# --------------------------------------------------------------------------- Coordinator


def test_coordinator_proposes_tier_b_action_at_elevated_severity():
    agent = CoordinatorAgent()
    result = agent.run(CoordinatorInput(incident_id="inc-1", asset_id="asset-p02", severity=SeverityBand.MEDIUM_HIGH))
    action_types = {p.action_type for p in result.proposals}
    assert "create_task" in action_types
    assert "recommend_operational_action" in action_types


def test_coordinator_does_not_propose_tier_b_action_at_low_severity():
    agent = CoordinatorAgent()
    result = agent.run(CoordinatorInput(incident_id="inc-1", asset_id="asset-p02", severity=SeverityBand.LOW))
    action_types = {p.action_type for p in result.proposals}
    assert "recommend_operational_action" not in action_types


# --------------------------------------------------------------------------- Handover


def test_handover_built_from_actual_state_not_hardcoded():
    from app.agents.types import NormalizedEvidenceItem, RiskOutput

    agent = HandoverAgent()
    items = [NormalizedEvidenceItem(source_type="telemetry", source_id="sig-1", claim="vibration up", is_observation=True, confidence=0.85)]
    risk = RiskOutput(
        severity=SeverityBand.MEDIUM_HIGH, score=75, confidence=0.72,
        uncertainty_statement="Composite score 75/100...", contributing_factors=["x"],
    )
    result = agent.run(
        HandoverInput(
            incident_id="inc-1", asset_tag="P-02", evidence_items=items, historian_matches=[],
            procedure_match=None, risk=risk, task_titles=["Investigate P-02"], outstanding_approvals=["recommend_operational_action"],
        )
    )
    assert "P-02" in result.what_changed
    assert any("sig-1" in e for e in result.evidence_considered)
    assert any("awaiting human approval" in u for u in result.unresolved)
    assert result.sop_references == ["No approved procedure found."]
