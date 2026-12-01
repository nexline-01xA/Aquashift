"""Keep test collection and application imports isolated from local settings.

app.main constructs a default application when imported, before individual
pytest fixtures run. Override the provider and database before that import so
tests never use the developer's database or initiate live model calls merely
because backend/.env selects a real provider. Individual tests may still
explicitly exercise other providers with mocks.
"""

import os

os.environ["AQUASHIFT_EXECUTION_PROVIDER"] = "LOCAL_DETERMINISTIC"
os.environ["AQUASHIFT_DB_PATH"] = ":memory:"
