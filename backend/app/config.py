"""Central configuration for AQUA//SHIFT.

Everything here is read from environment variables with safe, LOCAL-only
defaults. LOCAL_DETERMINISTIC requires zero configuration and zero external
credentials — that must remain true forever, per the build directive.

backend/.env is loaded automatically (if present) before any setting is
read — see load_env_file() below. Real process environment variables always
take precedence over .env file contents; this is python-dotenv's own
default behavior (override=False), not something layered on top of it.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.models.enums import ExecutionProvider

# Hackathon compliance floor: "Gemini 3.5 or newer accessed through Gemini
# API or Vertex AI" (All Things Agentic Hackathon, official rules §6,
# verified 2026-08-25: https://allthingsagentichackathon.devpost.com/rules).
# A floor check (>=), not an allowlist of known model names — this accepts
# any future 3.x/4.x+ model without needing a code change, and correctly
# rejects anything below 3.5 including malformed/unparseable model strings.
MIN_HACKATHON_GEMINI_VERSION = (3, 5)

_GEMINI_VERSION_PATTERN = re.compile(r"^gemini-(\d+)\.(\d+)(?:[.-]|$)")


def parse_gemini_version(model_id: str) -> tuple[int, int] | None:
    """Extracts (major, minor) from a model id like 'gemini-3.6-flash' or
    'gemini-3.5-flash-lite'. Returns None if the id doesn't match the
    'gemini-<major>.<minor>...' pattern at all (e.g. a bare resource path or
    an alias like 'gemini-flash-latest') — callers treat None as
    non-compliant rather than guessing."""
    match = _GEMINI_VERSION_PATTERN.match(model_id.strip().lower())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)))


def is_hackathon_compliant_gemini_model(model_id: str) -> bool:
    """Numeric tuple comparison, not string comparison — (3, 10) > (3, 9) is
    correctly True this way, whereas the strings "3.10" < "3.9" would be
    wrong. This is what lets a future gemini-3.10-flash or gemini-4.0-flash
    pass without a code change, while gemini-2.5-flash and gemini-3.1-flash
    (both real examples of what must be rejected) correctly fail."""
    parsed = parse_gemini_version(model_id)
    if parsed is None:
        return False
    return parsed >= MIN_HACKATHON_GEMINI_VERSION


_BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DOTENV_PATH = _BACKEND_DIR / ".env"


def load_env_file(path: Path | str | None = None) -> None:
    """Loads a .env file into os.environ, if the file exists. Silently a
    no-op if python-dotenv isn't installed (LOCAL_DETERMINISTIC-only
    deployments aren't required to install it) or the file doesn't exist.

    override=False (python-dotenv's own default) means a real process
    environment variable is NEVER overwritten by a .env value — that's the
    precedence rule, not something this function adds on top."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(dotenv_path=path or DEFAULT_DOTENV_PATH, override=False)


load_env_file()  # auto-load backend/.env at import time, if present


@dataclass(frozen=True)
class Settings:
    execution_provider: ExecutionProvider
    google_cloud_project: str | None
    google_cloud_location: str | None
    gemini_model: str | None
    google_api_key: str | None
    google_use_vertexai: bool


def _read_provider() -> ExecutionProvider:
    raw = os.environ.get("AQUASHIFT_EXECUTION_PROVIDER", "LOCAL_DETERMINISTIC").strip()
    try:
        return ExecutionProvider(raw)
    except ValueError:
        valid = ", ".join(p.value for p in ExecutionProvider)
        raise ValueError(
            f"AQUASHIFT_EXECUTION_PROVIDER={raw!r} is not a recognized provider. Valid values: {valid}"
        ) from None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        execution_provider=_read_provider(),
        google_cloud_project=os.environ.get("GOOGLE_CLOUD_PROJECT") or None,
        google_cloud_location=os.environ.get("GOOGLE_CLOUD_LOCATION") or None,
        gemini_model=os.environ.get("GEMINI_MODEL") or None,
        google_api_key=os.environ.get("GOOGLE_API_KEY") or None,
        google_use_vertexai=os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "false").strip().lower()
        in ("1", "true", "yes"),
    )


def reset_settings_cache() -> None:
    """Test-only helper: Settings is cached via lru_cache, but tests need to
    simulate different environment configurations within one process."""
    get_settings.cache_clear()
