"""Builds the 7-agent fleet for whichever ExecutionProvider is configured.

This is the ONE place that knows both provider implementations exist. Every
other module (orchestration, API, tests) only ever sees the same typed
Agent protocol regardless of which provider built the fleet — see
app/agents/base.py. The Safety Governor is deliberately not part of this
fleet: it is always deterministic application code, for every provider,
with no Gemini-backed variant, per the build directive's explicit
architectural rule.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.models.enums import ExecutionProvider
from app.repositories.sqlite_repository import SqliteRepository


@dataclass
class AgentFleet:
    sentinel: object
    historian: object
    evidence: object
    procedure: object
    risk: object
    coordinator: object
    handover: object


def build_agent_fleet(
    provider: ExecutionProvider,
    maintenance_repo: SqliteRepository,
    incident_repo: SqliteRepository,
    document_repo: SqliteRepository,
) -> AgentFleet:
    if provider is ExecutionProvider.LOCAL_DETERMINISTIC:
        from app.agents.coordinator import CoordinatorAgent
        from app.agents.evidence import EvidenceAgent
        from app.agents.handover import HandoverAgent
        from app.agents.historian import HistorianAgent
        from app.agents.procedure import ProcedureAgent
        from app.agents.risk import RiskAgent
        from app.agents.sentinel import SentinelAgent

        return AgentFleet(
            sentinel=SentinelAgent(),
            historian=HistorianAgent(maintenance_repo=maintenance_repo, incident_repo=incident_repo),
            evidence=EvidenceAgent(),
            procedure=ProcedureAgent(document_repo=document_repo),
            risk=RiskAgent(),
            coordinator=CoordinatorAgent(),
            handover=HandoverAgent(),
        )

    if provider is ExecutionProvider.GOOGLE_ADK_GEMINI:
        # Fail loudly and immediately if misconfigured — never construct a
        # fleet that will only discover it's broken on first use, and never
        # silently substitute LOCAL_DETERMINISTIC while claiming otherwise.
        from app.integrations.gemini_adk.adk_runner import require_google_config

        require_google_config()

        from app.agents.gemini.coordinator import GeminiCoordinatorAgent
        from app.agents.gemini.evidence import GeminiEvidenceAgent
        from app.agents.gemini.handover import GeminiHandoverAgent
        from app.agents.gemini.historian import GeminiHistorianAgent
        from app.agents.gemini.procedure import GeminiProcedureAgent
        from app.agents.gemini.risk import GeminiRiskAgent
        from app.agents.gemini.sentinel import GeminiSentinelAgent

        return AgentFleet(
            sentinel=GeminiSentinelAgent(),
            historian=GeminiHistorianAgent(maintenance_repo=maintenance_repo, incident_repo=incident_repo),
            evidence=GeminiEvidenceAgent(),
            procedure=GeminiProcedureAgent(document_repo=document_repo),
            risk=GeminiRiskAgent(),
            coordinator=GeminiCoordinatorAgent(),
            handover=GeminiHandoverAgent(),
        )

    raise ValueError(f"Unknown execution provider: {provider!r}")
