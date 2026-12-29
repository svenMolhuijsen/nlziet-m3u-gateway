"""A small persistent key-value store on SQLite, for synced NLZiet data.

Why a database at all: the guide and the on-demand catalogue are data NLZiet
publishes on a schedule, not something that changes per request. Keeping the
last synced copy on disk means a player asking for the guide, a film list or a
series never reaches NLZiet, and neither does a restart of this daemon - only
the sync does, at a pace this service chooses.

Why key-value and not tables per entity: every value here is a snapshot that
is read and replaced whole (a day of one channel's guide, the catalogue, one
series with its episodes). Nothing queries inside them, so columns would be
schema to migrate for no reader. Each row records when it was synced, which
is the only thing the sync logic asks.

Thread-safe by one lock: the HTTP server is threaded, and SQLite's own
locking is per connection. Writes are small and rare; a lock is simpler than
a connection pool and never the bottleneck.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path


class SqliteStore:
    def __init__(self, path: Path | str) -> None:
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS kv ("
                " key TEXT PRIMARY KEY,"
                " synced_at REAL NOT NULL,"
                " value TEXT NOT NULL)"
            )
            self._db.commit()

    def get(self, key: str) -> tuple[float, object] | None:
        """`(synced_at, value)` for `key`, or None if it was never synced."""
        with self._lock:
            row = self._db.execute(
                "SELECT synced_at, value FROM kv WHERE key = ?", (key,)
            ).fetchone()
        if row is None:
            return None
        return float(row[0]), json.loads(row[1])

    def put(self, key: str, value: object, synced_at: float | None = None) -> None:
        stamp = time.time() if synced_at is None else synced_at
        data = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            self._db.execute(
                "INSERT INTO kv (key, synced_at, value) VALUES (?, ?, ?)"
                " ON CONFLICT(key) DO UPDATE SET synced_at = excluded.synced_at,"
                " value = excluded.value",
                (key, stamp, data),
            )
            self._db.commit()

    def delete_prefix_except(self, prefix: str, keep: set[str]) -> None:
        """Drop rows under `prefix` that are not in `keep` (old guide days)."""
        with self._lock:
            keys = [
                r[0] for r in self._db.execute(
                    "SELECT key FROM kv WHERE key LIKE ? ESCAPE '\\'",
                    (prefix.replace("%", "\\%").replace("_", "\\_") + "%",),
                )
            ]
            stale = [(k,) for k in keys if k not in keep]
            if stale:
                self._db.executemany("DELETE FROM kv WHERE key = ?", stale)
                self._db.commit()


class MemoryStore:
    """The same contract in memory, for tests and for running without a disk."""

    def __init__(self) -> None:
        self._rows: dict[str, tuple[float, object]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> tuple[float, object] | None:
        with self._lock:
            row = self._rows.get(key)
        return None if row is None else (row[0], json.loads(json.dumps(row[1])))

    def put(self, key: str, value: object, synced_at: float | None = None) -> None:
        with self._lock:
            self._rows[key] = (time.time() if synced_at is None else synced_at,
                               json.loads(json.dumps(value)))

    def delete_prefix_except(self, prefix: str, keep: set[str]) -> None:
        with self._lock:
            for key in [k for k in self._rows if k.startswith(prefix) and k not in keep]:
                del self._rows[key]
