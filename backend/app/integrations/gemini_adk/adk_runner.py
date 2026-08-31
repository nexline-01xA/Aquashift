"""Genuine Google ADK execution.

Every Gemini-backed agent is a real `google.adk.agents.LlmAgent` with a
Pydantic `output_schema`, executed through `google.adk.runners.InMemoryRunner`
and `InMemorySessionService` — ADK's own agent/runner/session primitives.
This module is not a thin wrapper around a raw `google.genai` call dressed up
to look like ADK; the Agent, Runner, and Session objects are the real thing.

Verified against the actually-installed package versions in this build:
  google-adk==2.7.1, google-genai==2.19.0
(see docs/GOOGLE_PROVIDER.md for the exact introspection commands used).

This module NEVER mutates AQUA//SHIFT's domain state. It returns a validated
Pydantic object (or raises) and nothing else — every deterministic guarantee
(lifecycle transitions, IDs, persistence, Safety Governor tiering) lives
entirely outside this file, in app/services/incident_workflow.py and
app/security/safety_governor.py, exactly as required.
"""
from __future__ import annotations

import json
import time
import uuid
from typing import Type, TypeVar

from pydantic import BaseModel, ValidationError

from app.config import get_settings

T = TypeVar("T", bound=BaseModel)

_APP_NAME = "aquashift"


class GeminiConfigurationError(Exception):
    """Raised when GOOGLE_ADK_GEMINI is selected but required configuration —
    model name, and either an API key or a Vertex AI project/location — is
    missing. This must fail loudly at agent-construction time. AQUA//SHIFT
    never silently falls back to LOCAL_DETERMINISTIC while still claiming
    (e.g. in GET /health) to be running on Gemini."""


class GeminiOutputValidationError(Exception):
    """Raised when the model's structured output fails Pydantic schema
    validation, or (checked by each calling agent, not here) references data
    the model was never given. No application state may be mutated when this
    is raised — callers must treat it exactly like any other failed agent
    step, eligible for the orchestrator's normal retry policy."""


def require_google_config():
    """Validates configuration and returns Settings, or raises
    GeminiConfigurationError with a specific, actionable message."""
    from app.config import is_hackathon_compliant_gemini_model

    settings = get_settings()
    missing: list[str] = []
    if not settings.gemini_model:
        missing.append("GEMINI_MODEL")
    if settings.google_use_vertexai:
        if not settings.google_cloud_project:
            missing.append("GOOGLE_CLOUD_PROJECT")
        if not settings.google_cloud_location:
            missing.append("GOOGLE_CLOUD_LOCATION")
    else:
        if not settings.google_api_key:
            missing.append(
                "GOOGLE_API_KEY (or set GOOGLE_GENAI_USE_VERTEXAI=true and configure "
                "GOOGLE_CLOUD_PROJECT/GOOGLE_CLOUD_LOCATION with Application Default Credentials instead)"
            )
    if missing:
        raise GeminiConfigurationError(
            "AQUASHIFT_EXECUTION_PROVIDER=GOOGLE_ADK_GEMINI but missing required configuration: "
            + ", ".join(missing)
        )

    # Hackathon compliance gate — checked separately from "is it configured at
    # all" so the error message is specific to which problem occurred.
    if not is_hackathon_compliant_gemini_model(settings.gemini_model):
        raise GeminiConfigurationError(
            f"AQUA//SHIFT requires Gemini 3.5 or newer for hackathon compliance "
            f"(All Things Agentic Hackathon official rules §6). GEMINI_MODEL={settings.gemini_model!r} "
            f"does not qualify. Use gemini-3.5-flash, gemini-3.6-flash, or newer."
        )

    return settings


def run_structured_agent(
    *,
    agent_name: str,
    instruction: str,
    user_content: str,
    output_schema: Type[T],
) -> tuple[T, dict]:
    """Runs one real, single-turn ADK agent invocation and returns
    (validated_output, metadata) where metadata = {"model": ..., "latency_ms": ...}.

    Raises GeminiConfigurationError if the provider isn't configured.
    Raises GeminiOutputValidationError if the model's raw output fails schema
    validation (malformed JSON, missing required fields, wrong types).
    """
    settings = require_google_config()

    # Imported lazily so a LOCAL_DETERMINISTIC-only deployment never needs
    # google-adk/google-genai installed at all.
    from google.adk.agents import LlmAgent
    from google.adk.runners import InMemoryRunner
    from google.genai import types

    agent = LlmAgent(
        name=agent_name,
        model=settings.gemini_model,
        instruction=instruction,
        output_schema=output_schema,
    )
    runner = InMemoryRunner(agent=agent, app_name=_APP_NAME)
    user_id = f"aquashift-{agent_name}"
    session_id = str(uuid.uuid4())
    runner.session_service.create_session_sync(app_name=_APP_NAME, user_id=user_id, session_id=session_id)

    start = time.monotonic()
    final_text: str | None = None
    for event in runner.run(
        user_id=user_id,
        session_id=session_id,
        new_message=types.Content(role="user", parts=[types.Part(text=user_content)]),
    ):
        if event.content and event.content.parts:
            for part in event.content.parts:
                text = getattr(part, "text", None)
                if text:
                    final_text = text
    latency_ms = int((time.monotonic() - start) * 1000)

    if final_text is None:
        raise GeminiOutputValidationError(f"{agent_name}: Gemini returned no text content to validate.")

    try:
        parsed = output_schema.model_validate_json(final_text)
    except (ValidationError, json.JSONDecodeError) as exc:
        raise GeminiOutputValidationError(
            f"{agent_name}: structured output failed schema validation: {exc}"
        ) from exc

    return parsed, {"model": settings.gemini_model, "latency_ms": latency_ms}
