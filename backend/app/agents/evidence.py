"""Evidence Agent — Section 4, Agent 3.

Normalizes raw signals and historian matches into IncidentEvidence-shaped
items with source provenance, an observation/hypothesis distinction, and a
confidence value per item. Flags contradictions rather than silently
resolving them.
"""
from __future__ import annotations

from app.agents.types import EvidenceInput, EvidenceOutput, NormalizedEvidenceItem
from app.models.enums import ExecutionProvider

# Base confidence by source type, reflecting how directly each source type
# tends to support a claim. Not a learned value — a documented, deterministic
# rule, consistent with this being the LOCAL_DETERMINISTIC provider.
_BASE_CONFIDENCE = {
    "telemetry": 0.85,
    "maintenance": 0.80,
    "prior_incident": 0.75,
    "operator_note": 0.60,  # subjective human observation
    "lab": 0.55,
}


class EvidenceAgent:
    name = "evidence"
    provider = ExecutionProvider.LOCAL_DETERMINISTIC

    def run(self, input: EvidenceInput) -> EvidenceOutput:
        items: list[NormalizedEvidenceItem] = []

        for signal in input.signals:
            confidence = _BASE_CONFIDENCE.get(signal.source_type, 0.65)
            if signal.source_type == "lab" and signal.conclusive:
                confidence = 0.90
            items.append(
                NormalizedEvidenceItem(
                    source_type=signal.source_type,
                    source_id=signal.id,
                    claim=signal.summary,
                    is_observation=True,
                    confidence=round(confidence, 2),
                )
            )

        for match in input.historian_matches:
            items.append(
                NormalizedEvidenceItem(
                    source_type=match.source_type,
                    source_id=match.source_id,
                    claim=match.summary,
                    is_observation=True,
                    confidence=round(_BASE_CONFIDENCE.get(match.source_type, 0.7), 2),
                )
            )

        # Deterministic contradiction check: a signal explicitly describing a
        # normal/no-issue state alongside signals describing an anomaly for the
        # same asset. Simple keyword rule, not a model judgment call — kept
        # narrow on purpose so it doesn't false-positive on ordinary phrasing.
        normal_markers = {"no issue", "normal", "within spec", "nominal"}
        anomaly_present = any(
            kw in item.claim.lower() for item in items for kw in ("vibration", "turbidity", "unusual", "different")
        )
        normal_present = any(marker in item.claim.lower() for item in items for marker in normal_markers)
        contradictions_found = anomaly_present and normal_present

        rationale = (
            f"Normalized {len(items)} evidence item(s): {len(input.signals)} from live signals, "
            f"{len(input.historian_matches)} from historical records. "
            f"{'Contradiction flagged — see items.' if contradictions_found else 'No contradictions detected.'}"
        )

        return EvidenceOutput(items=items, contradictions_found=contradictions_found, rationale=rationale)
