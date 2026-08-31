"""Generic SQLite repository parameterized by a Pydantic model type.

Behind a small Protocol so Firestore (or anything else) can be swapped in
later without touching any service/agent code that depends on a repository.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Generic, Protocol, TypeVar

from pydantic import BaseModel

from app.repositories.db import Database

T = TypeVar("T", bound=BaseModel)


class Repository(Protocol[T]):
    def save(self, record: T) -> T: ...
    def get(self, record_id: str) -> T | None: ...
    def list(self, predicate: Callable[[T], bool] | None = None) -> list[T]: ...
    def delete(self, record_id: str) -> None: ...
    def count(self) -> int: ...


class SqliteRepository(Generic[T]):
    def __init__(self, db: Database, entity_type: str, model_cls: type[T]) -> None:
        self.db = db
        self.entity_type = entity_type
        self.model_cls = model_cls

    def save(self, record: T) -> T:
        record_id = getattr(record, "id")
        now = datetime.now(timezone.utc).isoformat()
        data = record.model_dump_json()
        with self.db.lock:
            cur = self.db.conn.execute(
                "SELECT created_at FROM entities WHERE entity_type=? AND id=?",
                (self.entity_type, record_id),
            )
            row = cur.fetchone()
            created_at = row[0] if row else now
            self.db.conn.execute(
                "INSERT INTO entities (entity_type, id, data, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(entity_type, id) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at",
                (self.entity_type, record_id, data, created_at, now),
            )
            self.db.conn.commit()
        return record

    def get(self, record_id: str) -> T | None:
        with self.db.lock:
            cur = self.db.conn.execute(
                "SELECT data FROM entities WHERE entity_type=? AND id=?",
                (self.entity_type, record_id),
            )
            row = cur.fetchone()
        if row is None:
            return None
        return self.model_cls.model_validate_json(row[0])

    def list(self, predicate: Callable[[T], bool] | None = None) -> list[T]:
        with self.db.lock:
            cur = self.db.conn.execute(
                "SELECT data FROM entities WHERE entity_type=? ORDER BY created_at ASC",
                (self.entity_type,),
            )
            rows = cur.fetchall()
        records = [self.model_cls.model_validate_json(r[0]) for r in rows]
        if predicate is not None:
            records = [r for r in records if predicate(r)]
        return records

    def delete(self, record_id: str) -> None:
        with self.db.lock:
            self.db.conn.execute(
                "DELETE FROM entities WHERE entity_type=? AND id=?", (self.entity_type, record_id)
            )
            self.db.conn.commit()

    def count(self) -> int:
        with self.db.lock:
            cur = self.db.conn.execute(
                "SELECT COUNT(*) FROM entities WHERE entity_type=?", (self.entity_type,)
            )
            return cur.fetchone()[0]
