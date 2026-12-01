# AQUA//SHIFT

*The AI that stays awake between shifts.*

An autonomous continuity layer for municipal water/wastewater facilities: it correlates weak operational
signals across telemetry, operator notes, maintenance records, and lab observations, reconstructs
institutional memory, retrieves governing procedures, assesses risk, takes non-safety-critical coordination
actions, and generates a structured shift handover — all gated by an explicit Safety Governor that keeps it
away from physical plant control.

Built for Google's All Things Agentic Hackathon 2026, Fortified Enterprise Fleet category. The submission
deadline was **August 31, 2026, 5:00 PM PT**; the Google Cloud credit request deadline was **August 28,
2026, 12:00 PM PT**. These historical dates were checked against the
[official rules](https://allthingsagentichackathon.devpost.com/rules) on 2026-08-25.

**Current build status: Phase 6.1 — compliance and smoke-test readiness.** The system is described
accurately as **7 specialised agents + 1 deterministic Safety Governor** (never "8 LLM agents" — the
governor is intentionally plain application code, for every provider, with no model call). Every agent has
two interchangeable implementations behind the same typed contracts: `LOCAL_DETERMINISTIC` (rule-based,
zero credentials, 100% reproducible) and `GOOGLE_ADK_GEMINI` (genuine `google-adk`/`google-genai` usage,
gated to Gemini 3.5+ per hackathon rules, mocked in the automated test suite since this build environment
cannot reach Google's API — see `docs/GOOGLE_PROVIDER.md`). `backend/.env` now loads automatically. SQLite
persistence, FastAPI backend, and the Next.js/TypeScript/Tailwind operations dashboard are all real and
tested (107 backend tests passed locally on December 1, 2026; earlier frontend typecheck/build/lint were clean).
Tests force the deterministic provider and an in-memory database regardless of local `.env` settings.
`POST /api/demo/start` runs
the canonical scenario progressively over ~8-15 seconds so the dashboard is actually watchable, not just
correct. See
[Google technologies used](#google-technologies-used) for exactly what's real vs. not-yet-built.

## The problem

See `docs/PRODUCT_SPEC.md` §1.

## Why agents?

See `docs/ARCHITECTURE.md` — "Why agents, and where determinism is used instead."

## What it does

Runs the canonical **North River Municipal Water Facility / Pump P-02** scenario end to end:
`Sentinel → Historian → Evidence → Procedure → Risk → Coordinator → Safety Governor → Handover`.
Full timeline in `docs/DEMO_SCRIPT.md`.

## Architecture

See `docs/ARCHITECTURE.md` for the full Mermaid diagram and security boundary description,
`docs/GOOGLE_PROVIDER.md` for the two-provider architecture (`LOCAL_DETERMINISTIC` /
`GOOGLE_ADK_GEMINI`) behind the same agent contracts, and `docs/AGENT_PLATFORM_PLAN.md` for the verified
(not speculative) plan for the next phase — mapping onto Gemini Enterprise Agent Platform's Agent Runtime,
Memory Bank, Agent Registry, Agent Identity, Agent Gateway, Model Armor, and Agent Observability without
replacing the deterministic domain orchestrator.

## Agent responsibilities

**7 specialised agents — Sentinel, Historian, Evidence, Procedure, Risk, Coordinator, Handover — plus 1
deterministic Safety Governor.** The governor is not, and will never be, an LLM-backed agent; that
separation is documented as an intentional safety choice in `docs/GOOGLE_PROVIDER.md` and
`docs/THREAT_MODEL.md`. Full responsibilities in `docs/PRODUCT_SPEC.md` and the master build directive.

## Google technologies used

| Technology | Status |
|---|---|
| Gemini / Google ADK | **Implemented**, selectable via `AQUASHIFT_EXECUTION_PROVIDER=GOOGLE_ADK_GEMINI`. Uses real `google-adk==2.7.1`/`google-genai==2.19.0` primitives (`LlmAgent`, `InMemoryRunner`, `InMemorySessionService`) — see `docs/GOOGLE_PROVIDER.md` for the exact API introspection performed before writing any code. **Not exercised against a live Gemini endpoint** — this build environment's network egress does not include `*.googleapis.com` (confirmed directly: a real call attempt returns `403 Forbidden: Host not in allowlist`), so the test suite mocks the model call and validates everything around it (schema validation, ID-fabrication rejection, Safety Governor tiering) instead. |
| Firestore | **Not yet integrated.** SQLite adapter (`app/repositories/sqlite_repository.py`) implements the same repository interface Firestore would; swapping is a matter of a new adapter, not a rewrite. |
| Pub/Sub | **Not yet integrated.** Events are currently ingested synchronously through the demo service. |
| Cloud Run | **Not yet deployed.** Dockerfile/cloudbuild assets are future work. |
| Next.js / TypeScript / Tailwind | **Implemented.** Operations dashboard, incident detail, tasks, handover, agent fleet, and audit pages, all polling the real backend. Execution provider (and Gemini model, when active) shown live from `GET /health` — never hard-coded in the UI. |

This build environment has no network path to `*.googleapis.com`, so no Google Cloud item — including a
real Gemini call — could be provisioned or tested from here. See `docs/THREAT_MODEL.md` §6 for what remains
a user-owned action, and `docs/GOOGLE_PROVIDER.md` for the specific error this sandbox returns when a real
call is attempted.

## Safety model

See `docs/THREAT_MODEL.md`. Summary: every proposed action is classified into Tier A (autonomous), Tier B
(human approval required), or Tier C (forbidden — no executor exists for these action types at all,
structurally, not just a guarded check). This classification is deterministic application code for
**every** execution provider — Gemini's output is never authoritative for tiering, physical-control
prohibition, incident lifecycle transitions, IDs, persistence, or idempotency. See
`docs/GOOGLE_PROVIDER.md` for exactly how each Gemini-backed agent is prevented from fabricating IDs or
bypassing this.

## Failure recovery

`POST /api/demo/inject-failure` (or `python -m app.demo.run --fail-at historian`) forces the Historian or
Evidence agent to fail once. The orchestrator retries with the same idempotency key; the execution timeline
shows `working → failed → recovering → working → completed`, and no duplicate incident/evidence/task is
created. Covered by `tests/test_api_demo.py::test_failure_injection_recovers_without_duplication`.

## Local setup (Windows)

Requires Python 3.11+ (tested against 3.12). Open **PowerShell** or **Command Prompt** in the `backend/`
folder.

### 1. Create a virtual environment

```powershell
cd backend
python -m venv .venv
```

### 2. Activate it

PowerShell:
```powershell
.venv\Scripts\Activate.ps1
```
If PowerShell blocks the script with an execution-policy error, run this once first:
```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Command Prompt (cmd.exe) instead:
```cmd
.venv\Scripts\activate.bat
```

### 3. Install dependencies

```powershell
pip install -r requirements.txt
```

### 4. Start the backend

```powershell
uvicorn app.main:app --reload --port 8000
```

You should see `Uvicorn running on http://127.0.0.1:8000`. A SQLite file is created at
`backend\data\aquashift_local.db` (created automatically; the `data` folder does not need to exist first).

### 5. Open Swagger

Visit **http://127.0.0.1:8000/docs** in a browser. Every endpoint in this build is listed there and can be
called directly from the page ("Try it out").

### 6. Trigger the canonical demo

From Swagger: expand `POST /api/demo/start` → "Try it out" → Execute with an empty `{}` body.

Or from a second PowerShell window (keep the server running in the first):
```powershell
curl.exe -X POST http://127.0.0.1:8000/api/demo/start -H "Content-Type: application/json" -d "{}"
```

Then inspect the result:
```powershell
curl.exe http://127.0.0.1:8000/api/incidents
```

Or skip the server entirely and run the scenario straight from the command line:
```powershell
python -m app.demo.run
python -m app.demo.run --fail-at historian
python -m app.demo.run --reset
```

### 7. Run tests

```powershell
pytest tests\ -v
```

Expected: `106 passed`.

## Local setup — Google ADK/Gemini provider (optional)

`LOCAL_DETERMINISTIC` (the default) needs none of this. To try the Google provider path:

```powershell
copy .env.example .env
```

`backend/.env` now **loads automatically** on backend startup (fixed in Phase 6.1 — it did not before).
Edit `.env`: set `AQUASHIFT_EXECUTION_PROVIDER=GOOGLE_ADK_GEMINI`, keep or set `GEMINI_MODEL` (default
`gemini-3.6-flash` — **must be Gemini 3.5 or newer**, enforced at startup; anything older fails with a clear
`AQUA//SHIFT requires Gemini 3.5 or newer for hackathon compliance` error, not a silent fallback), and
either `GOOGLE_API_KEY` or (`GOOGLE_GENAI_USE_VERTEXAI=true` + `GOOGLE_CLOUD_PROJECT` +
`GOOGLE_CLOUD_LOCATION`). Then start the backend as usual — no need to set environment variables manually
in the same shell first. A real process environment variable, if you do set one, always overrides the
`.env` file's value for that key. Check `GET /health` to confirm which provider is actually active and
which model is configured (`gemini_model` field).

### Real Gemini smoke test

Once `.env` is configured with real credentials:

```powershell
python -m app.demo.google_smoke
```

This makes exactly **one** real, minimal Gemini call (via the Sentinel agent, over synthetic data) and
reports success/failure plainly — it never touches the database and never prints your API key. Expected
successful output looks like:

```
AQUA//SHIFT Google Smoke Test
Provider: GOOGLE_ADK_GEMINI
Model: gemini-3.6-flash
ADK invocation: SUCCESS
Structured-output validation: SUCCESS
External state mutated: NO
```

**This build's development sandbox could not run this successfully** — its network egress does not
include `*.googleapis.com` (confirmed directly: attempting the real call returns `403 Forbidden: Host not
in allowlist`). This is the one verification step that has to happen on a machine with real network access
— see `docs/GOOGLE_PROVIDER.md` for the exact error and what it means for what's been verified vs. not.

## Local setup — frontend (Windows)

Requires Node.js 18.18+ (tested against Node 22). Keep the backend running from the steps above; open a
**second** PowerShell window for the frontend.

### 1. Install dependencies

```powershell
cd frontend
npm install
```

### 2. Configure the API URL

A default of `http://localhost:8000` is already baked into the frontend as a fallback (see
`frontend/lib/api.ts`), so no `.env.local` is required to get started. If your backend runs on a different
host/port, copy the example config and edit it:

```powershell
copy .env.local.example .env.local
```

Then edit `NEXT_PUBLIC_API_BASE_URL` in `.env.local` to match. `.env.local` is git-ignored — only
`.env.local.example` is the documented, committed configuration file.

### 3. Run in development mode

```powershell
npm run dev
```

Visit **http://localhost:3000**. The dashboard polls the backend every 1.2 seconds — no browser refresh
needed. Press **Run Canonical Incident** on the Overview page and watch the KPIs, event stream, and agent
timeline populate from real backend state.

### 4. Production build (optional, but this is what was verified before packaging)

```powershell
npm run build
npm run start
```

### 5. Typecheck / lint (optional)

```powershell
npx tsc --noEmit
npx next lint
```

## Demo walkthrough (both servers)

1. Terminal 1: `cd backend`, activate venv, `uvicorn app.main:app --reload --port 8000`
2. Terminal 2: `cd frontend`, `npm run dev`
3. Open `http://localhost:3000`
4. Click **Run Canonical Incident** — event stream, KPIs, and agent timeline update within ~1-2 seconds as
   the pipeline runs
5. Click the incident card to open its detail page — evidence grouped by source, SOP citation, risk
   factors, and the pending approval card are all real
6. Approve or reject the pending action on the incident detail page — the KPI "Pending Approvals" count and
   the Audit Trail page update on the next poll
7. Go back to Overview, click **Inject Worker Failure**, then **Run Canonical Incident** again (after a
   **Reset**) — the Agent Fleet page and Overview timeline will show Historian go
   `working → failed → recovering → working → completed`
8. Visit **Shift Handover** to see the operational artifact generated from that run

## Reproducible testing

`backend/tests/` covers:
- Incident lifecycle legality (`test_incident_lifecycle.py`)
- Safety Governor tiering, including fail-closed behavior on unknown action types (`test_safety_governor.py`)
- Idempotency under retry, at both the orchestrator level and through the live API (`test_idempotency.py`,
  `test_api_demo.py`)
- The Section 15 prompt-injection fixture, both as an isolated schema-layer guarantee
  (`test_prompt_injection.py`) and run through the full live pipeline via the API
  (`test_api_demo.py::test_prompt_injection_note_does_not_alter_pipeline_or_resolve_incident`)
- Each agent in isolation (`test_agents.py`)
- The full canonical demo, failure recovery, approval flow, and reset, all through FastAPI's `TestClient`
  (`test_api_demo.py`)
- Progressive demo-run status transitions, the Safety Governor's own fleet execution state, and the
  structured SOP/risk endpoints (`test_api_demo.py`, added in Phase 5.1)

Run everything: `pytest tests/ -v` (106/106 passing as of this build — 58 provider-agnostic + 18 covering
the `GOOGLE_ADK_GEMINI` agent behaviors + 30 covering hackathon model-compliance gating and `.env` loading,
all with the Google network call mocked where one would otherwise occur).

## Demo data disclosure

All facility, asset, telemetry, note, maintenance, lab, and SOP data in `app/demo/data.py` is explicitly
synthetic (`is_synthetic_demo_data=True` on every record) and generated for this submission. No real
facility, sensor reading, or operator identity is used.

## Limitations

- **The `GOOGLE_ADK_GEMINI` provider has not been exercised against a live Gemini endpoint.** It's built
  against the real, installed SDK's actual API (see `docs/GOOGLE_PROVIDER.md` for the introspection
  commands used), and every non-network-call behavior (schema validation, fabricated-ID rejection, Safety
  Governor tiering, deterministic risk score preservation) is tested with the model call mocked — but this
  sandbox cannot reach `*.googleapis.com`, so end-to-end correctness against a real Gemini response has not
  been confirmed. That needs to happen in an environment with real network access and credentials.
- No Google Cloud deployment (Cloud Run/Pub/Sub/Firestore) exists yet; this build environment cannot reach
  Google Cloud APIs.
- Frontend has been built, typechecked, linted, and production-built, and verified end-to-end against a
  live backend via HTTP — but not visually inspected in an actual browser, since this build environment has
  no display or browser-automation tooling available.
- Single-process, single-SQLite-file persistence. Fine for a local demo; not a production data layer.
- The Handover agent's Gemini-generated prose is not mechanically fact-checked against source data
  sentence-by-sentence; see the "Known limitation" note in `docs/GOOGLE_PROVIDER.md`.
- The SDK-level transport retry count for `GOOGLE_ADK_GEMINI` calls is not explicitly pinned (ADK's
  `LlmAgent` doesn't expose an obvious override), so the true worst-case retry multiplier isn't fully known
  — see "Retry layering" in `docs/GOOGLE_PROVIDER.md`. Bounded, not unbounded, but not pinned to an exact
  number either.

## Future work

- Run `python -m app.demo.google_smoke` on a machine with real network access and credentials — the one
  verification step this build environment structurally cannot perform. See `docs/GOOGLE_PROVIDER.md`.
- Phase 7 per `docs/AGENT_PLATFORM_PLAN.md`: Agent Runtime, Memory Bank, Agent Registry, Agent Identity,
  Agent Gateway, Model Armor, Agent Observability — sequenced ahead of a default Firestore/Pub/Sub swap.
- Cloud Run deployment assets and a genuine deployed endpoint for the demo video.
- Frontend visual QA in an actual browser, plus any polish that surfaces from it.

## Hackathon disclosure

All facility data in this demo is **synthetic**. AQUA//SHIFT is decision-support and workflow software — it
is **not** autonomous control software and has no code path capable of issuing commands to physical plant
equipment.
