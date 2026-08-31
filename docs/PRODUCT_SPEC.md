# AQUA//SHIFT — Product Specification

**Tagline:** The AI that stays awake between shifts.

## 1. Problem

Municipal water/wastewater facilities run 24/7 while human operators rotate through shifts. Operational
context — telemetry, operator notes, maintenance records, lab observations, incident history, SOPs — is
fragmented across systems and across shift boundaries. Individually, weak signals look harmless. The
dangerous failure mode is when several weak signals *combine* across systems and nobody connects them
before the next shift starts cold.

## 2. What AQUA//SHIFT is (and is not)

AQUA//SHIFT is an **autonomous continuity layer**: a multi-agent system that watches operational event
streams, correlates weak signals into incident candidates, reconstructs institutional memory, retrieves
governing procedures, assesses risk, takes *non-safety-critical* coordination actions, and produces a
structured shift handover.

**AQUA//SHIFT is decision-support and workflow software. It is explicitly NOT a control system.** It never
issues a command to physical plant equipment (pumps, valves, dosing systems). Every action that could
plausibly touch plant operations is either forbidden outright or gated behind explicit human approval. See
`THREAT_MODEL.md` for the enforcement mechanism (Safety Governor).

## 3. Judging-aligned priorities

- **Innovation & Operational Utility (40%)** — event-driven, not chat-driven. The system wakes on events
  and executes a multi-step workflow without a human prompting each step.
- **Architectural Discipline (30%)** — real agent separation, persistent state, retries, idempotency,
  auditability, scoped tools, an explicit safety boundary.
- **Demo & Production Readiness (30%)** — polished UI, reproducible README, tests, seed data, a genuine
  (not faked) Google Cloud deployment path with clearly labeled local fallbacks where cloud provisioning
  isn't available in the build environment.

## 4. Canonical demo scenario

**North River Municipal Water Facility** (synthetic). Pump P-02 has a maintenance history of intermittent
vibration. Over one shift, turbidity trends up (sub-threshold), P-02 vibration increases, an operator logs
a subjective note about flow noise, and a lab observation arrives that's suggestive but not conclusive on
its own. No single signal crosses an alert threshold. AQUA//SHIFT correlates the four signals, reconstructs
P-02's history, retrieves the relevant SOP section, scores risk, opens an incident, creates an investigation
task, and generates a handover — while requiring human approval before anything that touches operations.

## 5. Non-goals for the hackathon build

- No real physical SCADA/PLC integration of any kind (out of scope and disallowed by design).
- No claim of production-grade multi-tenant security; the security section is aligned with the demo's
  threat model, not a general-purpose enterprise deployment.
- No hidden model chain-of-thought exposed in the UI — only structured execution metadata and short
  rationale strings.

## 6. Definition of done for the hackathon submission

1. Deterministic domain engine (schemas, incident lifecycle, idempotency, Safety Governor tiering) — unit
   tested.
2. Agent fleet (8 agents) implemented against Google ADK where ADK/Gemini credentials are available in the
   deployment environment, with an explicitly labeled local simulation fallback that runs the same
   deterministic contracts so the demo is reproducible without live cloud credentials.
3. Event bus abstraction: Pub/Sub adapter (real) + in-process/file-backed adapter (local fallback).
4. Persistence abstraction: Firestore adapter (real) + SQLite/JSON adapter (local fallback).
5. Operational dashboard (Next.js) driven entirely by backend state — no hard-coded UI animations standing
   in for real execution.
6. Failure-injection demo path with visible retry/recovery in the timeline.
7. Security tests: prompt-injection-in-data fixture, idempotency-under-retry fixture.
8. Cloud Run deployment assets (Dockerfile, cloudbuild config, env template) — deployment itself requires a
   Google Cloud project and billing, which is a user-owned action (see `THREAT_MODEL.md` §6 and the
   README's Cloud Deployment section).
