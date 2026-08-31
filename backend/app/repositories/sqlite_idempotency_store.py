"""SQLite-backed idempotency store. Same Protocol as InMemoryIdempotencyStore
(app/repositories/idempotency_store.py), so the orchestrator doesn't care which
one it's holding. Using the persistent version means idempotency survives a
process restart too, not just retries within one run — required so that
POST /api/demo/start called again after a restart still dedupes correctly.
"""
from __future__ import annotations

from app.repositories.db import Database


class SqliteIdempotencyStore:
    _ENTITY_TYPE = "idempotency_key"

    def __init__(self, db: Database) -> None:
        self.db = db

    def has_seen(self, key: str) -> bool:
        with self.db.lock:
            cur = self.db.conn.execute(
                "SELECT 1 FROM entities WHERE entity_type=? AND id=?",
                (self._ENTITY_TYPE, key),
            )
            return cur.fetchone() is not None

    def record(self, key: str, result_ref: str) -> None:
        import json
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).isoformat()
        with self.db.lock:
            self.db.conn.execute(
                "INSERT INTO entities (entity_type, id, data, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(entity_type, id) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at",
                (self._ENTITY_TYPE, key, json.dumps({"result_ref": result_ref}), now, now),
            )
            self.db.conn.commit()

    def get_result_ref(self, key: str) -> str | None:
        import json

        with self.db.lock:
            cur = self.db.conn.execute(
                "SELECT data FROM entities WHERE entity_type=? AND id=?",
                (self._ENTITY_TYPE, key),
            )
            row = cur.fetchone()
        if row is None:
            return None
        return json.loads(row[0]).get("result_ref")
