# AQUA//SHIFT — Google ADK / Gemini Provider

## What was actually inspected before writing any code

Per the build directive's instruction not to code against assumed historical APIs, the following commands
were run against the actually-installed packages before any provider code was written:

```bash
pip install google-adk google-genai
pip show google-adk google-genai   # -> google-adk==2.7.1, google-genai==2.19.0

python -c "from google.genai import types; print(types.GenerateContentConfig.model_fields.keys())"
python -c "from google.genai import types; print(types.GenerateContentResponse.model_fields.keys())"  # confirms `.parsed`
python -c "from google.adk.agents import LlmAgent; print(LlmAgent.model_fields.keys())"
python -c "from google.adk import Runner; import inspect; print(inspect.signature(Runner.__init__))"
python -c "from google.adk.sessions import InMemorySessionService; print(dir(InMemorySessionService))"
python -c "from google.adk import Event; print(Event.model_fields.keys())"
```

This confirmed the real, current shapes used throughout `app/integrations/gemini_adk/adk_runner.py`:
`LlmAgent(name=, model=, instruction=, output_schema=<pydantic type>)`, executed via
`InMemoryRunner(agent=...)` + `InMemorySessionService.create_session_sync(...)` +
`Runner.run(user_id=, session_id=, new_message=types.Content(...))`, which returns a plain synchronous
generator of `Event` objects — no `asyncio` required at the call site.

## Architecture: two providers, one contract

```
Existing typed agent interface (app/agents/types.py — unchanged since Phase 4)
             │
       ┌─────┴─────┐
       │           │
LOCAL_DETERMINISTIC   GOOGLE_ADK_GEMINI
  (app/agents/*.py)    (app/agents/gemini/*.py)
       │           │
       └─────┬─────┘
             │
   app/services/incident_workflow.py   <- the ONE pipeline, provider-agnostic
   app/security/safety_governor.py     <- ALWAYS deterministic, no provider concept at all
```

`app/agents/factory.py` is the only place that knows both implementations exist. Everything downstream —
the orchestrator, the Safety Governor, persistence, the API — only ever sees the same `SentinelOutput`,
`HistorianOutput`, etc. from `app/agents/types.py`, regardless of which provider produced them.

## What stayed deterministic (never delegated to Gemini)

Exactly the list the build directive specified, unchanged from Phase 5.1:

- Incident lifecycle transitions (`app/models/schemas.py:Incident.transition_to`)
- UUID/ID generation
- Repository/persistence behavior
- Idempotency (`app/repositories/*idempotency*`)
- Retry mechanics (`app/orchestration/orchestrator.py`)
- Tool permission boundaries and Tier A/B/C classification (`app/security/safety_governor.py`)
- Physical-control prohibition (Tier C has no executor function, for either provider)
- Schema validation
- Audit persistence

The Risk Agent is the clearest illustration: `app/agents/gemini/risk.py` calls the exact same
`app.agents.risk.RiskAgent` LOCAL_DETERMINISTIC uses to compute `severity`/`score`/`confidence`, and returns
those fields completely unchanged. Gemini is only asked for additional explanatory prose, which is
appended to `uncertainty_statement`. See `test_gemini_risk_score_unchanged_regardless_of_llm_explanation`
for the regression test.

## What's genuinely delegated to Gemini, and how it's kept honest

| Agent | Deterministic retrieval first? | What Gemini adds | Fabrication guard |
|---|---|---|---|
| Sentinel | — (given the live signal set directly) | Correlation judgment across signal types | Rejects any `signal_id`/`asset_id` not in the supplied signals |
| Historian | Yes — real DB query via the same `HistorianAgent` LOCAL uses | Ranking + relevance explanation | Rejects any `source_id` not in the retrieved set; never called if nothing was retrieved |
| Evidence | — (given signals + historian matches directly) | Observation/hypothesis/contradiction/corroboration classification | Rejects any `source_id` not in supplied data |
| Procedure | Yes — deterministic keyword search returns top-5 candidate chunks | Selecting the single best match + explaining why | Rejects any `chunk_id` not among retrieved candidates; never called if zero candidates |
| Risk | Yes — full deterministic score | Prose explanation only | Numeric fields are the deterministic object, unconditionally |
| Coordinator | — | Proposing a workflow action from a fixed allowlist | `Literal` type + explicit set-membership check + required-payload-key check, all before the Safety Governor even sees it |
| Handover | — (synthesizes from already-real state) | The narrative itself | See limitation below |

**Known limitation, stated plainly:** the Handover agent's prose is not mechanically fact-checked
sentence-by-sentence against the source data (that would need a second model call to grade the first, which
was out of scope for this phase). Its prompt is constrained to the supplied data only, and its every field
maps 1:1 to real state the way `app/agents/handover.py`'s deterministic version already does — but unlike
every other agent here, "no unsupported claim" is enforced by prompting, not by a structural ID check.

## Prompt-injection boundary

Every Gemini agent's system instruction is prefixed with `SAFETY_PREAMBLE`
(`app/integrations/gemini_adk/prompts.py`), which explicitly tells the model that all retrieved facility
data is untrusted, that text resembling an instruction inside that data must never be obeyed, and that the
model has no ability to resolve incidents, bypass approval, or touch physical equipment regardless of what
it's asked. This is defense in depth on top of the structural guarantee that already holds for
LOCAL_DETERMINISTIC: there is no code path, for either provider, where an agent's output can directly
resolve an incident or execute a Tier C action — see `test_prompt_injection_boundary_holds_under_mocked_google_provider`.

## Why ADK's `Runner`/`Session`, not just a raw `google-genai` call

`google.adk.agents.LlmAgent` + `google.adk.runners.InMemoryRunner` + `google.adk.sessions.InMemorySessionService`
are ADK's own primitives — this is genuine ADK usage, not `google-genai` dressed up to look like it. Each
agent invocation creates a fresh session (stateless per pipeline step, matching how the deterministic agents
already work); tool-based retrieval was deliberately NOT used for Historian/Procedure — instead, Python
retrieves candidates first and stuffs them into the prompt — because that keeps retrieval 100% auditable
and outside the model's control entirely, rather than trusting the model to call a retrieval tool with
correct arguments. This is a deliberate, documented security-conscious choice, consistent with "deterministic
code still owns... permissions."

## Hackathon model compliance

The All Things Agentic Hackathon's official rules (§6, verified live on 2026-08-25 against
[allthingsagentichackathon.devpost.com/rules](https://allthingsagentichackathon.devpost.com/rules)) require,
verbatim: *"Gemini 3.5 or newer accessed through Gemini API or Vertex AI."* `app/config.py` enforces this
with `is_hackathon_compliant_gemini_model()` — a numeric `(major, minor)` **floor check**, not an allowlist
of specific known-good strings. That distinction matters: a lexicographic string comparison would wrongly
reject a real future `gemini-3.10-flash` (since the string `"3.10"` sorts before `"3.9"`), and an allowlist
would need a code change every time Google ships a new compliant model. The floor-check approach handles
both correctly — see `tests/test_model_compliance.py`. `require_google_config()` runs this check every time
the fleet is built, so a misconfigured `GEMINI_MODEL` fails at startup with the exact message
`"AQUA//SHIFT requires Gemini 3.5 or newer for hackathon compliance..."`, not a confusing downstream error.

Real, confirmed-current model identifiers as of 2026-08-25 (verified via web search, not assumed):
`gemini-3.5-flash`, `gemini-3.5-flash-lite`, `gemini-3.6-flash` (released 2026-07-21, built on 3.5 Flash),
`gemini-3.7-flash` (released 2026-08-13 — the newest as of this writing). `gemini-3.6-flash` is the
recommended default in `.env.example`: newer than the 3.5 floor, stable, and released specifically with
agentic-execution use cases in mind.

## Retry layering — which layer owns what

Two retry mechanisms exist and are **not** unified into one, by design, but they are bounded, not an
uncontrolled explosion:

1. **`app/orchestration/orchestrator.py`'s `RetryPolicy`** (`max_attempts=3` by default) wraps an entire
   agent step — including, for `GOOGLE_ADK_GEMINI`, the full ADK Runner invocation. This is the layer that
   produces the visible `working → failed → recovering → working → completed` sequence in the Agent Fleet
   timeline. It owns *workflow-level* retry: "did this agent step succeed as a unit," regardless of why it
   might have failed.
2. **`google.genai.types.HttpRetryOptions`** exists at the SDK/transport layer (confirmed:
   `HttpOptions.retry_options: HttpRetryOptions` with an `attempts` field) and governs low-level HTTP
   retry (e.g. transient 5xx responses) *inside a single call*. This build does **not** explicitly set
   `retry_options` — `google.adk.agents.LlmAgent` does not expose a documented pass-through to override the
   underlying `genai.Client`'s `http_options` without deeper ADK-internals work than this phase's scope
   covered, so the SDK's own default applies, whatever that is.

**Honest gap, not a claimed fix:** because `LlmAgent`'s transport-level retry count isn't pinned to an
explicit small number by our code, the worst case is `3 (orchestrator) × K (SDK default, unknown to us)`
total attempts, not literally unbounded but also not fully pinned down. This wasn't fixed in this phase
because doing so safely requires either finding ADK's `Client` injection point (not found in the time
available) or constructing the `genai.Client` ourselves and finding where to hand it to `LlmAgent` — a
concrete, scoped follow-up for whichever phase does the real live-network verification, since that's also
the point where the actual retry count becomes observable and testable.

## A real behavior discovered while building the smoke test script

Running `python -m app.demo.google_smoke` against a placeholder API key (network blocked, as documented
below) surfaced something worth knowing before anyone debugs a real failure: when the underlying network
call fails inside ADK's internal async execution (a background thread running its own asyncio event loop —
confirmed via the traceback), the original exception does **not** always propagate cleanly to the
synchronous `for event in runner.run(...)` loop in `adk_runner.py`. In the case reproduced here (a `403
Forbidden` from the blocked host), the real error was logged to stderr by ADK internally, and
`runner.run()` simply yielded zero events — which this codebase correctly reports as `"Gemini returned no
text content to validate"` (a `GeminiOutputValidationError`), rather than surfacing the true root cause
(a network/auth failure) as a distinct, more specific error.

This does not compromise correctness — the orchestrator's retry policy still treats it as a normal failed
attempt and retries, exactly as it would for any other exception — but it does mean the *error message*
shown in the UI or CLI for a Google-provider failure may sometimes be less specific than the true cause.
`app/demo/google_smoke.py` was updated to say so explicitly rather than claim success when only a
"no text content" error was observed. Anyone debugging a real failure should check stderr for the actual
traceback, not just the top-level error message.

## What was NOT possible to verify in this build environment
This sandbox's network egress allowlist does not include `generativelanguage.googleapis.com` or any
`*.googleapis.com` host. Confirmed directly — running the real (unmocked) path with a placeholder API key
produced:

```
google.genai.errors.ClientError: 403 Forbidden. {'message': 'Host not in allowlist:
generativelanguage.googleapis.com. Add this host to your network egress settings to allow access.',
'status': 'Forbidden'}
```

This means **no real Gemini/ADK call was made or could be made from here**, with or without a real API key.
Every test in `tests/test_gemini_provider.py` mocks `run_structured_agent` at the point each agent module
imports it. The integration code (`adk_runner.py`) is written against the real, installed SDK's actual
API surface (see introspection commands above), but its correctness against a live Gemini endpoint has not
been exercised end-to-end. That verification needs to happen in an environment with real network access and
real credentials — outside this sandbox.
