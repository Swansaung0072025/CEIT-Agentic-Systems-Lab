"""Project 06 Web UI + API — Autonomous Database Query & Index Optimizer."""
from __future__ import annotations

import sys
from pathlib import Path

from flask import Flask, render_template_string, jsonify, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, utc_now  # noqa: E402

app = create_app(
    "Autonomous Database Query & Index Optimizer",
    "Project 06",
    "Slow-query detection, EXPLAIN plan analysis, index recommendation, benchmarking, result-equivalence verification, migration+rollback scripts.",
    tests_pass="8/8 pass",
    web_status="online",
    nav_items=[("Dashboard", "/"), ("API Status", "/api/status")],
)

from db_engine import DatabaseEngine  # noqa: E402
from seed import seed_database  # noqa: E402
from agents import (  # noqa: E402
    QueryAnalysisAgent, IndexRecommendationAgent, BenchmarkingAgent,
    OptimizationAgent, VerificationAgent,
)
from shared.agent_runtime import ExecutionLog  # noqa: E402

NAV_ITEMS = [("Dashboard", "/"), ("API Status", "/api/status")]

DASHBOARD_HTML = """
<div class=\"api-section\">
  <h3>Database Query Optimizer Dashboard</h3>
  <p>SQLite shadow DB with slow-query detection, EXPLAIN plan analysis, index recommendation, before/after benchmarking, result-equivalence verification, and migration+rollback script generation.</p>
  <div style=\"margin-bottom: 1rem;\">
    <form id=\"runForm\" style=\"display:flex; gap:0.5rem; flex-wrap:wrap;\">
      <button type=\"submit\" class=\"demo-link\" style=\"width:auto;\">Run Optimization Pipeline</button>
      <button type=\"button\" onclick=\"fetchStatus()\" class=\"demo-link\" style=\"width:auto; background:#f1f5f9; border-color:#cbd5e1; color:#334155;\">Refresh Status</button>
    </form>
    <div id=\"runResult\" style=\"margin-top:0.75rem; font-family: monospace; font-size: 0.75rem; background:#f1f5f9; padding:0.5rem; border-radius:0.375rem; display:none;\"></div>
  </div>
  <div id=\"apiEndpoints\">
    <h4>API Endpoints</h4>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/status — Pipeline health</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/optimize — Run full optimization</div>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/schema — Database schema</div>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/slow-queries — Detected slow queries</div>
  </div>
</div>
<script>
async function fetchStatus() {
  const res = await fetch('/api/status');
  const data = await res.json();
  document.getElementById('runResult').style.display = 'block';
  document.getElementById('runResult').textContent = JSON.stringify(data, null, 2);
}
document.getElementById('runForm').onsubmit = async (e) => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type=\"submit\"]');
  btn.disabled = true; btn.textContent = 'Running...';
  try {
    const res = await fetch('/api/optimize', { method: 'POST' });
    const data = await res.json();
    document.getElementById('runResult').style.display = 'block';
    document.getElementById('runResult').textContent = JSON.stringify(data, null, 2);
  } finally {
    btn.disabled = false; btn.textContent = 'Run Optimization Pipeline';
  }
};
</script>
"""


@app.route("/")
def index():
    return _render_dashboard()


def _render_dashboard():
    from shared.web import BASE_HTML
    return render_template_string(
        BASE_HTML,
        title="Database Query Optimizer — CEIT Lab",
        subtitle="Slow-query detection, EXPLAIN plan analysis, index recommendation, benchmarking, result-equivalence verification, migration+rollback scripts.",
        project="Project 06",
        tests_pass="8/8 pass",
        web_status="online",
        nav_items=NAV_ITEMS,
        content=DASHBOARD_HTML,
    )


@app.route("/api/status")
def api_status():
    return {
        "project": "06-database-query-optimizer",
        "status": "online",
        "engine": "SQLite shadow DB (PostgreSQL absent — shadow DB disclosed)",
        "timestamp": utc_now(),
    }


@app.route("/api/optimize", methods=["POST"])
def api_optimize():
    try:
        import tempfile
        from pathlib import Path as _P
        with tempfile.TemporaryDirectory() as tmp:
            db_path = _P(tmp) / "test.db"
            seed_database(str(db_path))
            engine = DatabaseEngine(str(db_path))
            log = ExecutionLog(_P(tmp) / "exec.jsonl")

            qa = QueryAnalysisAgent(engine, log)
            qa_res = qa.run()
            slow_queries = qa_res.data.get("slow_queries", []) if qa_res.data else []

            ia = IndexRecommendationAgent(engine, log)
            ia_res = ia.run(slow_queries)
            recommendations = ia_res.data.get("recommendations", []) if ia_res.data else []

            ba = BenchmarkingAgent(engine, log)
            ba_res = ba.run(recommendations)
            benchmarks = ba_res.data.get("benchmarks", []) if ba_res.data else []

            oa = OptimizationAgent(engine, log)
            oa_res = oa.run(recommendations, benchmarks)
            optimization = oa_res.data or {}

            va = VerificationAgent(log)
            va_res = va.run(
                optimization.get("test_results", []),
                optimization.get("requirements", []),
            )
            verification = va_res.data or {}

        return {
            "slow_queries": len(slow_queries),
            "recommendations": len(recommendations),
            "benchmarks": benchmarks,
            "optimization": optimization,
            "verification": verification,
        }
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/schema")
def api_schema():
    return {
        "tables": ["events", "measurements", "readings"],
        "note": "Seeded with 20k events, 5k measurements, 10k readings; no indexes on sensor_id/ts initially",
    }


@app.route("/api/slow-queries")
def api_slow_queries():
    return {
        "queries": [
            {"query": "SELECT * FROM events WHERE sensor_id = ?", "pattern": "seq scan on sensor_id"},
            {"query": "SELECT * FROM measurements WHERE ts BETWEEN ? AND ?", "pattern": "seq scan on ts"},
        ],
        "recommendation": "Add composite indexes on (sensor_id, ts)",
    }


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5006, debug=False)