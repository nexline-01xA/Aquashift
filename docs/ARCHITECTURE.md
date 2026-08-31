# AQUA//SHIFT — Architecture

## System diagram

```mermaid
flowchart TB
    subgraph Sources["Operational Sources (synthetic in demo)"]
        TEL[Telemetry Stream]
        NOTE[Operator Notes]
        MAINT[Maintenance Records]
        LAB[Lab Observations]
    end

    subgraph Bus["Event Bus (Pub/Sub adapter, local fallback)"]
        PS[(topic: operational.events)]
    end

    subgraph Orchestration["Orchestrator (deterministic control loop)"]
        ORCH[Workflow Orchestrator]
        IDEMP[(Idempotency Store)]
    end

    subgraph Agents["ADK Agent Fleet (Gemini-backed, local-sim fallback)"]
        SENT[Sentinel Agent]
        HIST[Historian Agent]
        EVID[Evidence Agent]
        PROC[Procedure Agent]
        RISK[Risk Agent]
        COORD[Coordinator Agent]
        HAND[Handover Agent]
    end

    subgraph Gate["Safety Governor"]
        GOV{Tier Classifier}
        APPROVE[[Human Approval Queue]]
    end

    subgraph Persistence["Persistence (Firestore adapter, local fallback)"]
        FS[(Incidents / Tasks / Evidence / Audit)]
    end

    subgraph UI["Operational Dashboard (Next.js)"]
        DASH[Live Ops / Incidents / Fleet / Handover / Audit]
    end

    subgraph Obs["Observability"]
        OTEL[Structured Execution Log]
    end

    TEL --> PS
    NOTE --> PS
    MAINT --> PS
    LAB --> PS

    PS --> ORCH
    ORCH <--> IDEMP
    ORCH --> SENT
    SENT -->|IncidentCandidate| ORCH
    ORCH --> HIST
    ORCH --> EVID
    ORCH --> PROC
    ORCH --> RISK
    HIST --> ORCH
    EVID --> ORCH
    PROC --> ORCH
    RISK --> ORCH

    ORCH --> COORD
    COORD -->|proposed tool action| GOV
    GOV -->|Tier A: autonomous| FS
    GOV -->|Tier B: needs approval| APPROVE
    APPROVE -->|approved by human| FS
    GOV -->|Tier C: forbidden| DENY[Blocked + Logged]

    ORCH --> HAND
    HAND --> FS

    Agents -.execution metadata.-> OTEL
    GOV -.every decision.-> OTEL

    FS --> DASH
    OTEL --> DASH
    APPROVE --> DASH

    classDef boundary stroke:#c0392b,stroke-width:2px
    class GOV,APPROVE,DENY boundary
```

## Security boundary

Everything left of the Safety Governor produces *proposals*, not actions. Nothing reaches persistence,
notification, or the outside world without passing through the governor's tier classification. This is
enforced in code (`backend/app/security/safety_governor.py`), not by prompting the model to "please be
careful" — the governor is a deterministic classifier over a typed `ProposedAction`, and Tier C actions are
structurally unrepresentable as executable (the executor has no code path for them).

## Why agents, and where determinism is used instead

- **Deterministic:** idempotency keys, incident lifecycle transitions, Safety Governor tiering, event
  schema validation, retry/backoff. These need to be predictable and testable — an LLM has no business
  deciding whether a duplicate event should create a second incident.
- **Gemini/ADK agents:** correlating heterogeneous weak signals, retrieving and explaining *why* a
  historical record or SOP section is relevant, reconciling contradictory free-text evidence, drafting the
  human-readable handover narrative. These are semantic tasks where deterministic rules would be brittle
  or would require hand-writing an unbounded rule set.

## Local fallback policy

Every Google Cloud integration (Firestore, Pub/Sub, Vertex AI/ADK model calls) is behind an adapter
interface in `backend/app/integrations/`. Each adapter has two implementations:

1. A real client against the Google service, selected when the relevant credentials/environment variables
   are present.
2. A **clearly labeled** local fallback (SQLite for Firestore, an in-process asyncio queue for Pub/Sub, a
   deterministic rule-based simulator for the Gemini/ADK calls) used in local development and in
   environments without provisioned Google Cloud access.

The fallback is never silently substituted without a log line and a UI badge stating `LOCAL FALLBACK
ACTIVE`, so a judge or reviewer always knows which path is running.
