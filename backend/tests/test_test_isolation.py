"""Regression coverage for tests running beside a configured local .env."""

from app.main import app
from app.models.enums import ExecutionProvider


def test_default_app_import_is_isolated_from_local_configuration():
    assert app.state.ctx.execution_provider is ExecutionProvider.LOCAL_DETERMINISTIC
    assert app.state.ctx.db.db_path == ":memory:"
