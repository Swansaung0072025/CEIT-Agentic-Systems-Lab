# Project 06 — Autonomous Database Query & Index Optimizer

## What it is

An intelligent database performance optimization platform. It seeds a database, runs a representative workload, captures slow queries, analyzes execution plans (SQLite `EXPLAIN QUERY PLAN`, the PostgreSQL `EXPLAIN`/`EXPLAIN ANALYZE` equivalent), recommends indexes, benchmarks before/after, verifies result-set equivalence, and generates migration + rollback scripts.

## Real vs simulated

| Piece | Status |
|---|---|
| Database engine | REAL (SQLite via Python stdlib; PostgreSQL-compatible SQL subset) |
| Slow-query capture | REAL (measured query latency) |
| EXPLAIN query-plan analysis | REAL (`EXPLAIN QUERY PLAN`) |
| Index recommendation | REAL (derived from scan type in plan) |
| Benchmarking before/after | REAL (repeated timed executions) |
| Result-equivalence verification | REAL (row-set comparison) |
| Migration + rollback SQL generation | REAL (file output, never auto-applied) |
| PostgreSQL server | NOT PRESENT on host — SQLite shadow database used; limitation disclosed. Migration SQL is PostgreSQL-flavored where compatible. |

## Agents

- `query_analysis.py` — QueryAnalysisAgent: identifies slow queries from the query log.
- `index_recommendation.py` — IndexRecommendationAgent: inspects EXPLAIN plans, recommends indexes for full table scans.
- `benchmarking.py` — BenchmarkingAgent: measures before/after latency over repeated runs.
- `optimization.py` — OptimizationAgent: applies the recommended index in an isolated copy, benchmarks, decides.
- `verification.py` — VerificationAgent: checks query rewrite preserves results and re-runs tests after change.

## Run the acceptance demo

```powershell
cd C:\Users\NYAN SWAN SAUNG\CEIT-Agentic-Systems-Lab\projects\06-database-query-optimizer
python demo.py
```

Scenario: seeded database + slow query without index → optimizer detects it → recommends + applies index → benchmark shows measured improvement → result-equivalence verified → migration + rollback scripts written.

## Run the tests

```powershell
python -m pytest tests/ -v
```

Tests: slow query detection, index recommendation from plan, benchmark improvement measurement, result equivalence, migration/rollback generation, end-to-end optimization.

## Limitations

- No PostgreSQL server on this host; SQLite shadow database used. `EXPLAIN QUERY PLAN` output format differs from PostgreSQL `EXPLAIN (ANALYZE, BUFFERS)`, but the analysis logic (scan → index recommendation) is the same.
- Indexes are applied to an isolated database copy, never to a "production" database automatically.
- Migration/rollback SQL is generated to disk for review, not executed automatically.