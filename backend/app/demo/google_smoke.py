"""The smallest possible REAL Google-provider invocation.

Run with:  python -m app.demo.google_smoke

This makes exactly one live network call to Gemini (via the real ADK/genai
path — nothing here is mocked) using synthetic data, validates the typed
result, and reports success/failure plainly. It performs NO consequential
action: it does not touch the SQLite database, does not create an incident,
and never prints an API key.

This script could NOT be run to completion inside the sandbox that built
this codebase — that environment's network egress does not include
generativelanguage.googleapis.com (confirmed directly; see
docs/GOOGLE_PROVIDER.md). This is the one verification step that has to
happen on a machine with real network access and real credentials.
"""
from __future__ import annotations

import sys
import time


def main() -> int:
    print("AQUA//SHIFT Google Smoke Test")

    try:
        from app.config import get_settings
    except Exception as exc:  # noqa: BLE001
        print(f"FAILED: could not import app.config ({type(exc).__name__}: {exc})")
        return 1

    settings = get_settings()
    print(f"Provider: {settings.execution_provider.value}")

    if settings.execution_provider.value != "GOOGLE_ADK_GEMINI":
        print(
            "FAILED: AQUASHIFT_EXECUTION_PROVIDER is not GOOGLE_ADK_GEMINI. "
            "Set it in backend/.env or your process environment, then re-run."
        )
        return 1

    print(f"Model: {settings.gemini_model}")
    # Deliberately never print google_api_key or any credential value.

    try:
        from app.integrations.gemini_adk.adk_runner import (
            GeminiConfigurationError,
            GeminiOutputValidationError,
            require_google_config,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"FAILED: could not import the Google provider integration ({type(exc).__name__}: {exc})")
        return 1

    try:
        require_google_config()
    except GeminiConfigurationError as exc:
        print(f"FAILED: configuration error — {exc}")
        return 1

    # Sentinel is the lowest-risk component to smoke-test: it's a pure
    # judgment call over synthetic in-memory data, touches no repository,
    # and its output can't mutate anything even if this script kept running
    # past this point (it doesn't).
    try:
        from app.agents.gemini.sentinel import GeminiSentinelAgent
        from app.agents.types import SentinelInput
        from app.demo import data as demo_data
    except Exception as exc:  # noqa: BLE001
        print(f"FAILED: could not import agent/demo modules ({type(exc).__name__}: {exc})")
        return 1

    telemetry_events = demo_data.build_telemetry_events()
    note = demo_data.build_operator_note()
    lab = demo_data.build_lab_observation()
    signals = demo_data.build_raw_signals(telemetry_events, note, lab)

    agent = GeminiSentinelAgent()
    start = time.monotonic()
    try:
        result = agent.run(SentinelInput(facility_id=demo_data.FACILITY_ID, signals=signals))
    except GeminiOutputValidationError as exc:
        # IMPORTANT: this can mean either "the model's output failed schema
        # validation" OR "the underlying network/transport call failed
        # inside ADK's async execution and never reached the model at all" —
        # ADK does not always propagate the original network exception
        # cleanly to this synchronous call site; it can surface only as an
        # empty event stream, which this codebase reports as "no text
        # content." Do NOT claim the ADK invocation succeeded here; the
        # honest statement is that it did not complete successfully.
        print("ADK invocation: FAILED or INCOMPLETE — see error below")
        print(f"Structured-output validation: FAILED — {exc}")
        print(
            "If this says 'no text content', check stderr above for a root-cause traceback — "
            "it is very often a network or auth error that ADK did not surface as a normal exception here."
        )
        print("External state mutated: NO")
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"ADK invocation: FAILED — {type(exc).__name__}: {exc}")
        print("External state mutated: NO")
        return 1
    latency_ms = int((time.monotonic() - start) * 1000)

    print("ADK invocation: SUCCESS")
    print("Structured-output validation: SUCCESS")
    print("External state mutated: NO")
    print(f"Latency: {latency_ms}ms")
    print(f"Sentinel judged correlated={result.correlated}")
    print(f"Rationale: {result.rationale}")
    print()
    print("This confirms a real Gemini call completed end to end through the ADK Runner/Session path.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
