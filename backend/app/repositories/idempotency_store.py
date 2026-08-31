"""Idempotency store: guarantees that retrying an event or an agent step
cannot create a duplicate incident/task/evidence record.

Mitigation for T2 in docs/THREAT_MODEL.md.
"""
from __future__ import annotations

import threading
from typing import Protocol


class IdempotencyStore(Protocol):
    def has_seen(self, key: str) -> bool: ...
    def record(self, key: str, result_ref: str) -> None: ...
    def get_result_ref(self, key: str) -> str | None: ...


class InMemoryIdempotencyStore:
    """Local-dev / demo fallback. Thread-safe. Firestore-backed implementation
    should live in app/integrations/firestore/idempotency_store.py and satisfy
    the same Protocol."""

    def __init__(self) -> None:
        self._seen: dict[str, str] = {}
        self._lock = threading.Lock()

    def has_seen(self, key: str) -> bool:
        with self._lock:
            return key in self._seen

    def record(self, key: str, result_ref: str) -> None:
        with self._lock:
            self._seen[key] = result_ref

    def get_result_ref(self, key: str) -> str | None:
        with self._lock:
            return self._seen.get(key)

    def clear(self) -> None:
        """Test/demo-reset helper only."""
        with self._lock:
            self._seen.clear()


def make_idempotency_key(*parts: str) -> str:
    """Deterministic key derivation. Same inputs -> same key, always."""
    return "|".join(parts)
