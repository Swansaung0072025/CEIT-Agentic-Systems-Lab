"""Seed script: create a seeded database with a missing-index slow query."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db_engine import seed_database  # noqa: E402

if __name__ == "__main__":
    db_path = Path(__file__).resolve().parent / "demo.db"
    seed_database(db_path)
    print(f"Seeded database at {db_path}")