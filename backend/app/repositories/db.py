"""SQLite connection management for AQUA//SHIFT's local persistence.

Single generic table keyed by (entity_type, id), storing each Pydantic model
as a JSON blob. This is a deliberate simplification for the hackathon build:
it lets every domain entity share one repository implementation and one
migration-free schema, while still being genuine on-disk persistence that
survives process restart — which is what Section 9 of the build directive
requires ("Incidents must survive... service restart where possible").

When this is later swapped for Firestore, the natural mapping is
entity_type -> collection name, id -> document id, data -> document fields.
"""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS entities (
    entity_type TEXT NOT NULL,
    id TEXT NOT NULL,
    data TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (entity_type, id)
);
CREATE INDEX IF NOT EXISTS idx_entities_type ON entities(entity_type);
"""

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(db_path: str) -> threading.Lock:
    with _locks_guard:
        if db_path not in _locks:
            _locks[db_path] = threading.Lock()
        return _locks[db_path]


class Database:
    """Thin wrapper around a single SQLite file. One Database instance is
    shared across all repositories for a given AppContext so they see a
    consistent view and share the same write lock (SQLite serializes writers
    anyway; this just makes contention explicit and testable)."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = _lock_for(db_path)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL;") if db_path != ":memory:" else None
        with self.lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    @property
    def conn(self) -> sqlite3.Connection:
        return self._conn

    def wipe(self) -> None:
        """Demo-reset helper: deletes every row. Schema stays intact."""
        with self.lock:
            self._conn.execute("DELETE FROM entities;")
            self._conn.commit()

    def close(self) -> None:
        self._conn.close()
