"""Risk Agent — Section 4, Agent 5.

Prioritizes; does not operate the facility. Produces a transparent, coarse
risk score built from explicit named factors, with an explicit uncertainty
statement. Deliberately coarse bands rather than fake decimal precision.
"""
from __future__ import annotations

from app.agents.types import RiskInput, RiskOutput
from app.models.enums import ExecutionProvider, SeverityBand

_CRITICALITY_WEIGHT = {"low": 0, "medium": 10, "high": 20, "critical": 30}


class RiskAgent:
    name = "risk"
    provider = ExecutionProvider.LOCAL_DETERMINISTIC

    def run(self, input: RiskInput) -> RiskOutput:
        factors: list[str] = []
        score = 0

        distinct_sources = {item.source_type for item in input.evidence_items}
        score += min(len(distinct_sources), 5) * 10
        factors.append(f"{len(distinct_sources)} distinct corroborating source type(s)")

        if input.historian_matches:
            score += 15
            factors.append(f"{len(input.historian_matches)} historical precedent(s) for this asset")

        criticality_weight = _CRITICALITY_WEIGHT.get(input.asset_criticality, 10)
        score += criticality_weight
        factors.append(f"asset criticality = {input.asset_criticality}")

        avg_confidence = (
            sum(item.confidence for item in input.evidence_items) / len(input.evidence_items)
            if input.evidence_items
            else 0.0
        )
        uncertainty = round(1 - avg_confidence, 2)
        if uncertainty > 0.30:
            score -= 5
            factors.append(f"material evidence uncertainty ({uncertainty}) — score tempered")

        if not input.procedure_found:
            score += 5
            factors.append("no approved procedure located — treated as an additional unknown")

        score = max(0, min(100, score))

        if score >= 80:
            severity = SeverityBand.HIGH
        elif score >= 60:
            severity = SeverityBand.MEDIUM_HIGH
        elif score >= 35:
            severity = SeverityBand.MEDIUM
        else:
            severity = SeverityBand.LOW

        uncertainty_statement = (
            f"Composite score {score}/100 from {len(factors)} named factor(s). Average evidence "
            f"confidence {avg_confidence:.2f} ({'material' if uncertainty > 0.30 else 'limited'} "
            f"uncertainty). This is a coarse severity band for workflow escalation, not a "
            f"calibrated probability of failure."
        )

        return RiskOutput(
            severity=severity,
            score=score,
            confidence=round(avg_confidence, 2),
            uncertainty_statement=uncertainty_statement,
            contributing_factors=factors,
        )
