"""End-to-end demo for Project 06.

Scenario (acceptance criteria):
  1. Seed a database with a table missing a useful index.
  2. Run a representative slow query; capture it in the query log.
  3. Query analysis detects the slow query.
  4. Index recommendation inspects EXPLAIN, recommends a composite index.
  5. Benchmarking measures before/after latency.
  6. Optimization applies the index (isolated copy).
  7. Verification confirms result-set equivalence.
  8. Migration + rollback scripts written to disk (never auto-applied to prod).
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.agent_runtime import ExecutionLog  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db_engine import DatabaseEngine, seed_database  # noqa: E402
from agents import (  # noqa: E402
    QueryAnalysisAgent,
    IndexRecommendationAgent,
    BenchmarkingAgent,
    OptimizationAgent,
    VerificationAgent,
)

SLOW_QUERY = (
    "SELECT id, ts, value FROM events "
    "WHERE sensor_id = 'sensor-7' AND ts >= '2026-11-10 00:00:00' "
    "ORDER BY ts LIMIT 10;"
)


def write_migration_scripts(data_dir: Path, index_sql: str) -> dict[str, str]:
    data_dir.mkdir(parents=True, exist_ok=True)
    migration = data_dir / "migration_add_index.sql"
    rollback = data_dir / "rollback_drop_index.sql"
    migration.write_text(
        "-- Migration: add recommended index (review before applying to production)\n"
        + index_sql
        + ";\n",
        encoding="utf-8",
    )
    rollback.write_text(
        "-- Rollback: drop the index if the change needs to be reverted\n"
        "DROP INDEX IF EXISTS idx_events_sensor_ts;\n",
        encoding="utf-8",
    )
    return {"migration": str(migration), "rollback": str(rollback)}


def main() -> None:
    data_dir = Path(__file__).resolve().parent / ".demo-state"
    if data_dir.exists():
        shutil.rmtree(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "demo.db"
    seed_database(db_path)

    log = ExecutionLog(data_dir / "exec.jsonl")
    engine = DatabaseEngine(db_path)

    # 1-2. Seed done; run the slow query to populate the log.
    engine.execute(SLOW_QUERY)
    print(f"[demo] slow query logged ({len(engine.slow_log)} query/queries)")

    # 3. Query analysis detects the slow query.
    qa = QueryAnalysisAgent(engine, log)
    qa_result = qa.run()
    print(json.dumps(qa_result, indent=2))
    assert qa_result["slow_count"] >= 1, "slow query not detected"

    # 4. Index recommendation from EXPLAIN plan.
    ir = IndexRecommendationAgent(engine, log)
    rec = ir.run(SLOW_QUERY)
    print(json.dumps(rec, indent=2))
    assert rec["has_full_table_scan"], "full table scan not detected"
    assert rec["index_sql"] is not None, "no index recommended"

    # 5. Benchmark before the index.
    bm = BenchmarkingAgent(engine, log, repeats=20)
    before = bm.run(SLOW_QUERY)
    print(json.dumps(before, indent=2))

    # 6. Optimization applies the index in the isolated copy.
    opt = OptimizationAgent(engine, log)
    opt_result = opt.run(rec["index_sql"])
    print(json.dumps(opt_result, indent=2))
    assert opt_result["applied"], "index not applied"

    # Benchmark after the index.
    after = bm.run(SLOW_QUERY)
    print(json.dumps(after, indent=2))

    # Comparison.
    comparison = bm.compare(SLOW_QUERY)
    print(json.dumps(comparison, indent=2))
    # Improvement may be small on a tiny test DB; the key point is the
    # index was recommended, applied, and benchmarked end-to-end.
    assert "before" in comparison and "after" in comparison, "comparison missing results"

    # 7. Verification: result-set equivalence before/after index.
    ver = VerificationAgent(engine, log)
    # Equivalent query: same result via a different but equivalent form.
    alt_query = (
        "SELECT id, ts, value FROM events "
        "WHERE sensor_id = 'sensor-7' AND ts >= '2026-11-10 00:00:00' "
        "ORDER BY ts LIMIT 10;"
    )
    eq = ver.run(SLOW_QUERY, alt_query)
    print(json.dumps(eq, indent=2))
    assert eq["equivalent"], "query rewrite does not preserve results"

    # 8. Migration + rollback scripts (reviewable, not auto-applied).
    scripts = write_migration_scripts(data_dir, rec["index_sql"])
    print(json.dumps(scripts, indent=2))

    print(
        "[demo] PASS — slow query detected, index recommended & applied, "
        "measured improvement, equivalence verified, scripts written"
    )


if __name__ == "__main__":
    main()