"""Tests proving backend/.env loads automatically, and that a real process
environment variable always takes precedence over a .env value — the exact
regression the build directive asked for.

Uses a snapshot/restore fixture rather than monkeypatch alone, because
load_env_file() writes directly to os.environ (that's what python-dotenv
does), which monkeypatch does not automatically track or clean up.
"""
from __future__ import annotations

import os

import pytest

from app.config import get_settings, load_env_file, reset_settings_cache

_MANAGED_KEYS = (
    "AQUASHIFT_EXECUTION_PROVIDER",
    "GEMINI_MODEL",
    "GOOGLE_API_KEY",
    "GOOGLE_CLOUD_PROJECT",
    "GOOGLE_CLOUD_LOCATION",
    "GOOGLE_GENAI_USE_VERTEXAI",
)


@pytest.fixture(autouse=True)
def _snapshot_and_restore_env():
    """load_env_file() mutates os.environ directly (that's what
    python-dotenv does) — monkeypatch doesn't know about those writes, so
    without this fixture a value set by one test's temp .env could leak into
    the next test."""
    original = {key: os.environ.get(key) for key in _MANAGED_KEYS}
    yield
    for key, value in original.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    reset_settings_cache()


def test_dotenv_file_configures_settings(tmp_path):
    for key in _MANAGED_KEYS:
        os.environ.pop(key, None)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "AQUASHIFT_EXECUTION_PROVIDER=GOOGLE_ADK_GEMINI\n"
        "GEMINI_MODEL=gemini-3.6-flash\n"
        "GOOGLE_API_KEY=from-dotenv-file\n"
    )

    load_env_file(env_file)
    reset_settings_cache()
    settings = get_settings()

    assert settings.gemini_model == "gemini-3.6-flash"
    assert settings.google_api_key == "from-dotenv-file"
    assert settings.execution_provider.value == "GOOGLE_ADK_GEMINI"


def test_process_environment_variable_overrides_dotenv_value(tmp_path):
    """The exact regression requested: a real environment variable set
    before load_env_file() runs must NOT be overwritten by the .env file's
    value for the same key."""
    os.environ.pop("GEMINI_MODEL", None)
    os.environ["GOOGLE_API_KEY"] = "from-real-process-env"

    env_file = tmp_path / ".env"
    env_file.write_text(
        "GEMINI_MODEL=gemini-3.6-flash\n"
        "GOOGLE_API_KEY=from-dotenv-should-be-ignored\n"
    )

    load_env_file(env_file)
    reset_settings_cache()
    settings = get_settings()

    # GEMINI_MODEL wasn't set in the process env, so the .env value applies.
    assert settings.gemini_model == "gemini-3.6-flash"
    # GOOGLE_API_KEY WAS set in the process env, so it must win.
    assert settings.google_api_key == "from-real-process-env"


def test_missing_dotenv_file_is_a_silent_noop(tmp_path):
    """load_env_file() must not raise if the file doesn't exist — e.g. a
    fresh checkout with no backend/.env yet, which is the expected state for
    LOCAL_DETERMINISTIC (zero configuration required)."""
    nonexistent = tmp_path / "does-not-exist" / ".env"
    load_env_file(nonexistent)  # must not raise
    reset_settings_cache()
    settings = get_settings()
    assert settings.execution_provider.value == "LOCAL_DETERMINISTIC"


def test_local_deterministic_requires_zero_env_configuration():
    for key in _MANAGED_KEYS:
        os.environ.pop(key, None)
    reset_settings_cache()
    settings = get_settings()
    assert settings.execution_provider.value == "LOCAL_DETERMINISTIC"
    assert settings.gemini_model is None
    assert settings.google_api_key is None
