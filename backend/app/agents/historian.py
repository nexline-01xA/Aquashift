"""Historian Agent — Section 4, Agent 2.

Recovers institutional memory: prior maintenance records and prior incidents
for the asset in question, with real record IDs. Never invents history — if
nothing exists, it says so.
"""
from __future__ import annotations

from app.agents.types import HistorianInput, HistorianMatch, HistorianOutput
from app.models.enums import ExecutionProvider, IncidentStatus
from app.repositories.sqlite_repository import SqliteRepository


class HistorianAgent:
    name = "historian"
    provider = ExecutionProvider.LOCAL_DETERMINISTIC

    def __init__(self, maintenance_repo: SqliteRepository, incident_repo: SqliteRepository) -> None:
        self.maintenance_repo = maintenance_repo
        self.incident_repo = incident_repo

    def run(self, input: HistorianInput) -> HistorianOutput:
        maintenance_records = self.maintenance_repo.list(
            predicate=lambda m: m.asset_id == input.asset_id
        )
        prior_incidents = self.incident_repo.list(
            predicate=lambda i: (
                i.asset_id == input.asset_id
                and i.id != input.exclude_incident_id
                and i.status != IncidentStatus.DETECTED
            )
        )

        matches = [
            HistorianMatch(
                source_type="maintenance",
                source_id=m.id,
                summary=m.summary,
                observed_at=m.observed_at,
            )
            for m in maintenance_records
        ] + [
            HistorianMatch(
                source_type="prior_incident",
                source_id=i.id,
                summary=f"{i.title} (severity {i.severity.value if i.severity else 'unassessed'}, "
                f"status {i.status.value})",
                observed_at=i.created_at,
            )
            for i in prior_incidents
        ]

        if matches:
            rationale = (
                f"Found {len(maintenance_records)} maintenance record(s) and "
                f"{len(prior_incidents)} prior incident(s) referencing asset {input.asset_id}."
            )
        else:
            rationale = f"No historical maintenance records or prior incidents found for asset {input.asset_id}."

        return HistorianOutput(matches=matches, rationale=rationale)
