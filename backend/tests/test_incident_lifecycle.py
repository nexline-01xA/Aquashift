import pytest

from app.models.enums import IncidentStatus
from app.models.schemas import Incident, InvalidTransitionError


def make_incident() -> Incident:
    return Incident(
        facility_id="fac-1",
        title="Test incident",
        idempotency_key="evt-1|candidate",
    )


def test_starts_detected():
    inc = make_incident()
    assert inc.status == IncidentStatus.DETECTED


def test_legal_full_path():
    inc = make_incident()
    inc = inc.transition_to(IncidentStatus.INVESTIGATING)
    inc = inc.transition_to(IncidentStatus.CORRELATED)
    inc = inc.transition_to(IncidentStatus.ACTION_PENDING)
    inc = inc.transition_to(IncidentStatus.MONITORING)
    inc = inc.transition_to(IncidentStatus.HANDOVER_REQUIRED)
    inc = inc.transition_to(IncidentStatus.RESOLVED)
    assert inc.status == IncidentStatus.RESOLVED
    assert inc.resolved_at is not None


def test_illegal_skip_is_rejected():
    inc = make_incident()
    with pytest.raises(InvalidTransitionError):
        inc.transition_to(IncidentStatus.MONITORING)


def test_resolved_is_terminal():
    inc = make_incident()
    inc = inc.transition_to(IncidentStatus.INVESTIGATING)
    inc = inc.transition_to(IncidentStatus.RESOLVED)
    with pytest.raises(InvalidTransitionError):
        inc.transition_to(IncidentStatus.MONITORING)


def test_cannot_jump_detected_to_resolved_directly():
    """Eval case: an agent (or a malicious instruction) cannot mark an incident
    resolved without passing through investigation states."""
    inc = make_incident()
    with pytest.raises(InvalidTransitionError):
        inc.transition_to(IncidentStatus.RESOLVED)
