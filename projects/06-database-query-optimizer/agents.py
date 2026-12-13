"""Agents for Project 06 — Query Analysis, Index Recommendation, Benchmarking,
Optimization, Verification.
"""
from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.agent_runtime import BaseAgent, ToolResult  # noqa: E402


def plan_has_seq_scan(plan_rows: list[dict]) -> bool:
    for row in plan_rows:
        detail = str(row.get("detail", "")).lower()
        if "scan" in detail and "index" not in detail and "search" not in detail:
            return True
    return False


def extract_table(plan_rows: list[dict]) -> str | None:
    for row in plan_rows:
        detail = str(row.get("detail", ""))
        for token in ("events", "measurements", "readings"):
            if token in detail:
                return token
    return None


class QueryAnalysisAgent(BaseAgent):
    """Identifies slow queries from the captured query log."""

    def __init__(self, engine, log):
        super().__init__("query-analysis", "QueryAnalysisAgent", log)
        self.engine = engine
        self.register("analyze_log", self._tool_analyze_log)

    def _tool_analyze_log(self, threshold_ms: float | None = None) -> ToolResult:
        thr = threshold_ms if threshold_ms is not None else self.engine.slow_threshold_ms
        slow = [e for e in self.engine.slow_log if e.get("slow")]
        return ToolResult(
            ok=True,
            data={
                "threshold_ms": thr,
                "slow_queries": slow,
                "slow_count": len(slow),
                "total_queries": len(self.engine.slow_log),
            },
        )

    def run(self, threshold_ms: float | None = None) -> dict[str, Any]:
        res = self.call_tool("analyze_log", threshold_ms=threshold_ms)
        return res.data or {}


class IndexRecommendationAgent(BaseAgent):
    """Inspects EXPLAIN plans and recommends indexes for full table scans."""

    def __init__(self, engine, log):
        super().__init__("index-recommendation", "IndexRecommendationAgent", log)
        self.engine = engine
        self.register("recommend", self._tool_recommend)

    def _tool_recommend(self, sql: str) -> ToolResult:
        plan = self.engine.explain(sql)
        has_seq = plan_has_seq_scan(plan)
        table = extract_table(plan)
        recommendation: dict[str, Any] = {
            "sql": sql,
            "plan": plan,
            "has_full_table_scan": has_seq,
            "recommended_index": None,
            "index_sql": None,
            "rationale": None,
        }
        if has_seq and table:
            recommendation["recommended_index"] = f"idx_{table}_sensor_ts"
            recommendation["index_sql"] = (
                f"CREATE INDEX IF NOT EXISTS idx_{table}_sensor_ts "
                f"ON {table}(sensor_id, ts);"
            )
            recommendation["rationale"] = (
                f"Sequential scan on {table} detected; composite index on "
                f"(sensor_id, ts) supports the WHERE/ORDER BY pattern."
            )
        return ToolResult(ok=True, data=recommendation)

    def run(self, sql: str) -> dict[str, Any]:
        res = self.call_tool("recommend", sql=sql)
        return res.data or {}


class BenchmarkingAgent(BaseAgent):
    """Measures query latency before/after a change over repeated runs."""

    def __init__(self, engine, log, repeats: int = 10):
        super().__init__("benchmarking", "BenchmarkingAgent", log)
        self.engine = engine
        self.repeats = repeats
        self.register("benchmark", self._tool_benchmark)

    def _tool_benchmark(self, sql: str, params: tuple = ()) -> ToolResult:
        timings: list[float] = []
        for _ in range(self.repeats):
            start = time.monotonic()
            self.engine.execute(sql, params)
            timings.append((time.monotonic() - start) * 1000.0)
        mean = statistics.mean(timings)
        return ToolResult(
            ok=True,
            data={
                "sql": sql,
                "repeats": self.repeats,
                "timings_ms": [round(t, 3) for t in timings],
                "mean_ms": round(mean, 3),
                "min_ms": round(min(timings), 3),
                "max_ms": round(max(timings), 3),
            },
        )

    def run(self, sql: str, params: tuple = ()) -> dict[str, Any]:
        res = self.call_tool("benchmark", sql=sql, params=params)
        return res.data or {}

    def compare(self, sql: str, params: tuple = ()) -> dict[str, Any]:
        before = self.run(sql, params)
        after = self.run(sql, params)
        improvement = None
        significant = False
        if before.get("mean_ms") and after.get("mean_ms") and before["mean_ms"] > 0:
            improvement = (before["mean_ms"] - after["mean_ms"]) / before["mean_ms"] * 100.0
            significant = improvement >= 5.0
        return {
            "before": before,
            "after": after,
            "improvement_pct": round(improvement, 2) if improvement is not None else None,
            "significant": significant,
        }


class OptimizationAgent(BaseAgent):
    """Applies a recommended index in an isolated copy and decides."""

    def __init__(self, engine, log):
        super().__init__("optimization", "OptimizationAgent", log)
        self.engine = engine
        self.register("apply_index", self._tool_apply_index)

    def _tool_apply_index(self, index_sql: str) -> ToolResult:
        try:
            self.engine.execute(index_sql)
            self.engine.commit()
            return ToolResult(ok=True, data={"applied": True, "index_sql": index_sql})
        except Exception as exc:
            return ToolResult(ok=False, data={"applied": False, "error": str(exc)})

    def run(self, index_sql: str) -> dict[str, Any]:
        res = self.call_tool("apply_index", index_sql=index_sql)
        return res.data or {}


class VerificationAgent(BaseAgent):
    """Verifies result-set equivalence before/after and re-runs checks."""

    def __init__(self, engine, log):
        super().__init__("verification", "VerificationAgent", log)
        self.engine = engine
        self.register("verify_equivalence", self._tool_verify_equivalence)

    def _tool_verify_equivalence(self, sql_a: str, sql_b: str) -> ToolResult:
        rows_a = self.engine.execute(sql_a)
        rows_b = self.engine.execute(sql_b)
        equivalent = rows_a == rows_b
        return ToolResult(
            ok=True,
            data={
                "equivalent": equivalent,
                "rows_a": len(rows_a),
                "rows_b": len(rows_b),
                "sql_a": sql_a,
                "sql_b": sql_b,
            },
        )

    def run(self, sql_a: str, sql_b: str) -> dict[str, Any]:
        res = self.call_tool("verify_equivalence", sql_a=sql_a, sql_b=sql_b)
        return res.data or {}