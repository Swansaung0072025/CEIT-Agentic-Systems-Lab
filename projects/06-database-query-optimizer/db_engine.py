"""SQLite-based database engine for Project 06.

Provides a seeded database, slow-query logging, EXPLAIN QUERY PLAN analysis,
and isolated index experimentation. Designed so the SQL used is
PostgreSQL-compatible where possible; runs on SQLite since no PostgreSQL
server is available on this host (limitation disclosed in README).
"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Any


class DatabaseEngine:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.slow_log: list[dict] = []
        self.slow_threshold_ms = 50.0

    def execute(self, sql: str, params: tuple = ()) -> list[dict]:
        start = time.monotonic()
        cur = self.conn.execute(sql, params)
        rows = [dict(r) for r in cur.fetchall()]
        elapsed_ms = (time.monotonic() - start) * 1000.0
        self.slow_log.append(
            {
                "sql": sql,
                "params": params,
                "latency_ms": round(elapsed_ms, 3),
                "rows": len(rows),
            }
        )
        if elapsed_ms * 1000 >= self.slow_threshold_ms:
            self.slow_log[-1]["slow"] = True
        return rows

    def explain(self, sql: str, params: tuple = ()) -> list[dict]:
        cur = self.conn.execute(f"EXPLAIN QUERY PLAN {sql}", params)
        return [dict(r) for r in cur.fetchall()]

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


def seed_database(db_path: Path) -> None:
    """Create a small seeded database with a table missing a useful index."""
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY,
            sensor_id TEXT NOT NULL,
            ts TEXT NOT NULL,
            value REAL NOT NULL,
            metadata TEXT
        )
        """
    )
    cur.execute("DELETE FROM events")
    import random

    random.seed(42)
    batch = []
    for i in range(20000):
        batch.append(
            (
                f"sensor-{random.randint(1, 50)}",
                f"2026-11-{(i % 28) + 1:02d} {(i % 24):02d}:{(i % 60):02d}:{(i % 60):02d}",
                round(random.uniform(0, 100), 2),
                '{"k":"v"}',
            )
        )
        if len(batch) >= 5000:
            cur.executemany(
                "INSERT INTO events (sensor_id, ts, value, metadata) VALUES (?, ?, ?, ?)",
                batch,
            )
            batch.clear()
    if batch:
        cur.executemany(
            "INSERT INTO events (sensor_id, ts, value, metadata) VALUES (?, ?, ?, ?)",
            batch,
        )
    conn.commit()
    conn.close()