"""Tests for the hackathon model-compliance gate.

The All Things Agentic Hackathon official rules (§6, verified 2026-08-25)
mandate "Gemini 3.5 or newer accessed through Gemini API or Vertex AI." These
tests prove the gate uses numeric version comparison (not lexicographic
string comparison, which would incorrectly reject "3.10" as less than "3.9"),
accepts any real or future-released 3.5+ model without a code change, and
integrates correctly with the provider's overall configuration check.
"""
from __future__ import annotations

import pytest

from app.config import (
    is_hackathon_compliant_gemini_model,
    parse_gemini_version,
    reset_settings_cache,
)
from app.integrations.gemini_adk.adk_runner import GeminiConfigurationError, require_google_config


# --------------------------------------------------------------------------- parse_gemini_version


@pytest.mark.parametrize(
    "model_id,expected",
    [
        ("gemini-3.5-flash", (3, 5)),
        ("gemini-3.5-flash-lite", (3, 5)),
        ("gemini-3.6-flash", (3, 6)),
        ("gemini-3.7-flash", (3, 7)),
        ("gemini-2.5-flash", (2, 5)),
        ("gemini-3.10-flash", (3, 10)),  # hypothetical future model
        ("GEMINI-3.6-FLASH", (3, 6)),  # case-insensitive
    ],
)
def test_parse_gemini_version_extracts_major_minor(model_id, expected):
    assert parse_gemini_version(model_id) == expected


@pytest.mark.parametrize("model_id", ["gemini-flash-latest", "projects/x/locations/y/models/z", "", "not-a-model"])
def test_parse_gemini_version_returns_none_for_unparseable(model_id):
    assert parse_gemini_version(model_id) is None


# --------------------------------------------------------------------------- is_hackathon_compliant_gemini_model


@pytest.mark.parametrize(
    "model_id",
    ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.7-flash", "gemini-4.0-flash"],
)
def test_compliant_models_accepted(model_id):
    assert is_hackathon_compliant_gemini_model(model_id) is True


@pytest.mark.parametrize(
    "model_id",
    ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-1.5-flash", "gemini-3.1-flash", "gemini-3.4-flash"],
)
def test_below_floor_models_rejected(model_id):
    assert is_hackathon_compliant_gemini_model(model_id) is False


def test_unparseable_model_rejected_not_silently_accepted():
    """Fail closed: a model id the parser can't understand must not be
    treated as compliant just because we couldn't check it."""
    assert is_hackathon_compliant_gemini_model("gemini-flash-latest") is False


def test_numeric_comparison_not_lexicographic():
    """The specific bug this guards against: as strings, "3.10" < "3.9"
    (because '1' < '9' at the first differing character), but as the numbers
    they represent, 3.10 > 3.9. A lexicographic implementation would wrongly
    reject a real future 3.10 release."""
    assert is_hackathon_compliant_gemini_model("gemini-3.10-flash") is True
    assert "gemini-3.10-flash" < "gemini-3.9-flash"  # string comparison gets this backwards
    assert parse_gemini_version("gemini-3.10-flash") > parse_gemini_version("gemini-3.9-flash")  # numeric comparison gets it right


# --------------------------------------------------------------------------- integration with require_google_config


@pytest.fixture(autouse=True)
def _clean_google_env(monkeypatch):
    for key in ("GEMINI_MODEL", "GOOGLE_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_LOCATION"):
        monkeypatch.delenv(key, raising=False)
    reset_settings_cache()
    yield
    reset_settings_cache()


def test_require_google_config_rejects_below_floor_model(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-key")
    reset_settings_cache()
    with pytest.raises(GeminiConfigurationError, match="requires Gemini 3.5 or newer"):
        require_google_config()


def test_require_google_config_accepts_compliant_model(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.6-flash")
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-key")
    reset_settings_cache()
    settings = require_google_config()  # must not raise
    assert settings.gemini_model == "gemini-3.6-flash"


def test_require_google_config_reports_missing_config_before_compliance():
    """Missing GEMINI_MODEL entirely is a different error than "wrong
    version" — the message should say what's actually missing."""
    reset_settings_cache()
    with pytest.raises(GeminiConfigurationError, match="GEMINI_MODEL"):
        require_google_config()
