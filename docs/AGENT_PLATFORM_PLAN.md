# AQUA//SHIFT — Agent Platform Plan (Phase 7 target)

**Status: plan only. Nothing in this document is implemented yet.** It exists so Phase 7 maps onto Google's
*current* enterprise agent platform deliberately, rather than defaulting to "swap SQLite for Firestore" and
calling it done. Everything cited below was verified against live Google documentation on 2026-08-25 — see
the source URL on each claim.

## Why this document exists

The Fortified Enterprise Fleet track's own judging criteria (verified against the hackathon's official
rules page, §8, 2026-08-25) score "Architectural Discipline & Tech Stack" at 30% and explicitly ask: *"Is
there a clear, strictly enforced separation of concerns between agents? Is the inter-agent routing logic
failure-tolerant?"* — and the track's recommended tech list (§6) names Agent Registry, Agent Runtime, Memory
Bank, Agent Identity, Agent Gateway, Model Armor, and Agent Observability by name. This plan maps each of
those onto what AQUA//SHIFT already has, and is explicit about what stays exactly as-is.

## The one rule that governs every mapping below

**AQUA//SHIFT's deterministic domain orchestrator remains the single source of truth for lifecycle,
persistence, idempotency, safety, approvals, and state transitions — for every phase, including this one.**
Nothing in Google's platform replaces `app/services/incident_workflow.py` or
`app/security/safety_governor.py`. Where a Google service offers its own state or session concept (Agent
Runtime sessions, Memory Bank), AQUA//SHIFT treats it as an *additional*, subordinate store — never a second
competing state machine. If a mapping below would require the domain orchestrator to defer to a Google
service's notion of "what state is the incident in," that mapping is wrong and not included here.

## Current architecture (Phase 6, verified working)

```
7 specialised agents (LOCAL_DETERMINISTIC or GOOGLE_ADK_GEMINI)
             +
deterministic Safety Governor (no provider concept — always plain code)
             +
deterministic domain workflow (app/services/incident_workflow.py)
             +
SQLite persistence, single-process FastAPI backend
```

Every Gemini-backed agent already runs through genuine `google.adk.agents.LlmAgent` +
`google.adk.runners.InMemoryRunner` + `InMemorySessionService` — see `docs/GOOGLE_PROVIDER.md`. This is the
"Full integration" support tier for ADK on Agent Runtime (verified:
[Agent Runtime overview](https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/runtime),
"Supported frameworks" table — ADK is the only framework at the "Full integration" tier; LangChain/
LangGraph/AG2/LlamaIndex get "Agent Platform SDK integration"; everything else needs a "Custom template").
That's a genuine reason to have chosen ADK, not an incidental one.

## Mapping table

| Google component | What it is (verified) | How it maps onto AQUA//SHIFT | What does NOT change |
|---|---|---|---|
| **Agent Runtime** | "A fully-managed, opinionated runtime... deploy, operate, and scale agentic applications" ([docs](https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/runtime)). API resource name is `ReasoningEngine` for backwards compatibility. Deployable via `adk deploy agent_engine` (confirmed installed and runnable in this build — `google-adk==2.7.1` ships a real `adk` CLI with `deploy agent_engine`, `deploy cloud_run`, and `deploy gke` subcommands) or the [Agents CLI](https://google.github.io/agents-cli/), Google's newer unified scaffold/evaluate/deploy/publish/observe tool. | Each of the 7 `app/agents/gemini/*.py` `LlmAgent` instances is already Agent-Runtime-shaped. Long-running/async execution (Phase 5.1's progressive demo playback) is a candidate to eventually run as an Agent Runtime-hosted agent instead of a Python background thread — but only for the *agent's own reasoning step*, not for the incident pipeline's control flow. | The pipeline that calls each agent (`run_incident_pipeline`) stays exactly where it is — a plain Python function orchestrating typed calls, whether those calls hit a local ADK Runner or a remote Agent Runtime endpoint. |
| **Memory Bank** | "Long-term, cross-session memory that personalizes agent interactions" ([overview](https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank)); has its own [ADK quickstart](https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank/adk-quickstart). | Genuine fit for the Historian Agent specifically: today, Historian's "institutional memory" is a deterministic SQL query over `maintenance_record`/`incident` tables. Memory Bank could hold *cross-session, semantically-searchable* operator/shift context (e.g. "operators have mentioned P-02 sounding off 3 times this quarter, not just the one seeded record") that a SQL query over structured fields can't easily surface. | Historian's deterministic retrieval-first-then-rank pattern (see `docs/GOOGLE_PROVIDER.md`) is unchanged — Memory Bank would be an *additional* candidate source feeding the same "retrieve first, Gemini ranks/explains, reject fabricated IDs" pipeline, not a replacement for it. |
| **Agent Registry** | "Central repository for publishing, versioning, and discovering enterprise-approved agents" (rules §6). Lives under the platform's "Govern" section ([Agent Registry docs](https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/agent-registry)). | Each of the 7 agents becomes a registerable, versioned entry — directly addresses the judging criteria's "cataloguing/discovery" language for this track. | Registration is metadata about the agents; it doesn't change how `app/agents/factory.py` builds the fleet at runtime. |
| **Agent Identity** | Zero-trust access control ([overview](https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/agent-identity-overview)), also documented specifically for Agent Runtime ([Agent Identity with Agent Runtime](https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/agent-identity)). | Each agent gets its own scoped identity rather than a single shared `GOOGLE_API_KEY`/service account for the whole fleet — meaningfully tightens the "tools are properly isolated and scoped for security" judging language. | The Safety Governor's Tier A/B/C classification is unrelated to *who* is calling — Agent Identity governs authentication/authorization for reaching Google's APIs at all, not AQUA//SHIFT's own action-tiering logic. |
| **Agent Gateway** | "Unified routing and policy enforcement" (rules §6); [overview](https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/gateways/agent-gateway-overview). | Would sit in front of Agent Runtime-hosted agents for policy enforcement at the network/routing layer. | Does not replace the Safety Governor. Agent Gateway governs *network* routing/policy; the Safety Governor governs *domain* action tiering (create a task vs. touch physical equipment). Two different layers, both needed, neither substitutes for the other. |
| **Model Armor** | "Inline guardrails to block prompt injection, tool poisoning, and PII leaks" (rules §6); configurable [on a gateway](https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/configure-model-armor). | A second, platform-level layer on top of AQUA//SHIFT's existing prompt-injection defense (`SAFETY_PREAMBLE` + structural ID-fabrication rejection — see `docs/GOOGLE_PROVIDER.md`). Defense in depth: our own guard is agent-code-level and works regardless of deployment target; Model Armor would be infrastructure-level and catches classes of attack (tool poisoning) our current design doesn't specifically target since we don't expose live tool-calling to any agent yet. | The existing `test_prompt_injection_note_does_not_alter_pipeline_or_resolve_incident` guarantee doesn't get weaker or stronger from this — it's a second, independent layer, not a dependency. |
| **Agent Observability** | "OpenTelemetry-compliant audit logs and end-to-end reasoning chain traces" (rules §6); [overview](https://docs.cloud.google.com/gemini-enterprise-agent-platform/optimize/observability/overview). `google-adk` already depends on `opentelemetry-api`/`opentelemetry-sdk` (confirmed in this build's installed package metadata). | Natural extension of the existing `AgentExecution`/`AuditEvent`/`ToolExecution` records — those could additionally emit real OTel spans instead of (or alongside) SQLite rows. | AQUA//SHIFT's rule that no hidden chain-of-thought is ever exposed (only structured execution metadata and short rationale) applies identically to whatever telemetry backend receives it. |

## The exact ADK deployment seam (verified, not speculated)

```
$ adk deploy --help
Commands:
  agent_engine  Deploys an agent to Agent Engine.
  cloud_run     Deploys an agent to Cloud Run.
  gke           Deploys an agent to GKE.
```

("Agent Engine" is the ADK CLI's name for the resource `docs.cloud.google.com` now calls "Agent Runtime" —
the docs page explicitly notes the resource kept its old REST name, `ReasoningEngine`, for backwards
compatibility, even though the product name changed.) This confirms the migration seam is real and already
installed in this build: an `app/agents/gemini/*.py` `LlmAgent` is deployable via `adk deploy agent_engine`
without restructuring the agent definition itself. What Phase 7 would need to add is a deployment
entrypoint/manifest — not a rewrite of the agents.

## Explicitly not decided yet

- Whether Agent Runtime hosting is worth doing for *every* agent or only the ones that benefit most
  (Historian + Memory Bank is the clearest win; Sentinel/Evidence/Risk arguably don't need it).
- Whether Pub/Sub replaces the current synchronous event-ingestion path, or only feeds the progressive demo
  playback layer.
- Persistence: this plan deliberately does not commit to Firestore yet. The repository interface
  (`app/repositories/sqlite_repository.py`) is already shaped to make that swap mechanical whenever it
  happens — but "mechanical" isn't the same as "worth doing before the higher-value platform integrations
  above," which was the whole point of not just doing Firestore first.

## Hackathon logistics (verified 2026-08-25)

- Submission deadline: **August 31, 2026, 5:00 PM PT** ([Devpost](https://allthingsagentichackathon.devpost.com/), official rules §4).
- $150 Google Cloud credit request form deadline: **August 28, 2026, 12:00 PM PT, or while supplies last**
  (official rules §5: [request form](https://forms.gle/riGhgDSHkHeMx8Ca6)).
- Mandatory for every category, verified verbatim from the official rules (§6): *"1) Gemini 3.5 or newer
  accessed through Gemini API or Vertex AI, 2) AND at least one Google Agent Framework: Google ADK, GenAI
  SDK, Antigravity SDK or GenKit 3) AND at least one Google Cloud infrastructure service (such as Cloud Run,
  Cloud SQL, Firestore, GKE, Pub/Sub)."* AQUA//SHIFT satisfies (1) and (2) as of Phase 6; (3) is exactly the
  Firestore/Cloud Run work this document is deliberately sequencing *after* the platform-fit decisions above.
