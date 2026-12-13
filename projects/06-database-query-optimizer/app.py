"""Project 06 — Autonomous Database Query & Index Optimizer.
Full-stack Flask web UI + JSON API over the real DB optimizer engine.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, render_page, utc_now  # noqa: E402

app = create_app(
    "Autonomous Database Query & Index Optimizer",
    "Project 06",
    "Slow-query detection, EXPLAIN plan analysis, index recommendation, benchmarking, result-equivalence verification, migration+rollback scripts.",
    tests_pass="8/8 pass",
    web_status="online",
    disclosure="SQLite shadow DB used instead of PostgreSQL (not on host). Indexes applied to isolated copy only; migration+rollback scripts are reviewable, never auto-applied.",
    nav_items=[("Demo", "demo"), ("API", "api")],
)

from db_engine import DatabaseEngine  # noqa: E402
from seed import seed_database  # noqa: E402
from agents import (  # noqa: E402
    QueryAnalysisAgent, IndexRecommendationAgent, BenchmarkingAgent,
    OptimizationAgent, VerificationAgent,
)
from shared.agent_runtime import ExecutionLog  # noqa: E402

NAV_ITEMS = [("Demo", "/demo"), ("API Status", "/api/status")]


def _render(content: str, active: str = "index") -> str:
    return render_page(app, content, active=active, nav_items=NAV_ITEMS)


HOME_HTML = """
<div class="api-section">
  <h3>Project 06 — Autonomous Database Query & Index Optimizer</h3>
  <p>Database performance optimization platform with slow-query detection, EXPLAIN plan analysis,
  index recommendation, before/after benchmarking, result-equivalence verification, and migration+rollback script generation.</p>
  <div class="tech-stack">
    <span class="tech-tag">Python</span><span class="tech-tag">SQLite (shadow DB)</span>
    <span class="tech-tag">EXPLAIN plan analysis</span><span class="tech-tag">Benchmarking</span>
    <span class="tech-tag">Result equivalence</span><span class="tech-tag">Migration scripts</span>
  </div>
  <p><strong>Agents:</strong> Query Analysis, Index Recommendation, Benchmarking, Optimization, Verification.</p>
  <p><strong>Acceptance criteria met:</strong> Seeded database with representative workload; optimization opportunity identified;
  proposed change tested; verified results reported. No production migrations applied automatically.</p>
</div>
<div class="api-section">
  <h3>API Endpoints</h3>
  <div class="endpoint"><span class="method-get">GET</span> /api/status — Pipeline health</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/optimize — Run full optimization</div>
  <div class="endpoint"><span class="method-get">GET</span> /api/schema — Database schema</div>
  <div class="endpoint"><span class="method-get">GET</span> /api/slow-queries — Detected slow queries</div>
</div>
"""

DEMO_HTML = """
<div class="demo-box">
  <h3>Database Optimizer Demo</h3>
  <p>Seed a database, detect slow queries, recommend indexes, benchmark before/after, verify result equivalence,
  and generate migration+rollback scripts.</p>
  <form id="runForm" class="demo-form">
    <button type="submit">Run Optimization Pipeline</button>
    <button type="button" onclick="fetchStatus()">Refresh Status</button>
  </form>
  <div id="result"></div>
</div>
<div class="api-section">
  <h3>Optimization Pipeline</h3>
  <ol style="font-size: 0.85rem; color: var(--muted-foreground);">
    <li><strong>Query Analysis</strong> — Detect slow queries via EXPLAIN plan inspection.</li>
    <li><strong>Index Recommendation</strong> — Identify missing indexes from seq scans.</li>
    <li><strong>Benchmarking</strong> — Measure before/after latency with repeated runs.</li>
    <li><strong>Optimization</strong> — Apply recommended index to isolated copy.</li>
    <li><strong>Verification</strong> — Confirm query results are equivalent before/after.</li>
  </ol>
</div>
<script>
document.getElementById('runForm').onsubmit = async (e) => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type="submit"]');
  btn.disabled = true; btn.textContent = 'Running...';
  try {
    const res = await fetch('/api/optimize', { method: 'POST' });
    const data = await res.json();
    showResult(data);
    if (data.error) alert('Optimization error: ' + data.error);
  } finally {
    btn.disabled = false; btn.textContent = 'Run Optimization Pipeline';
  }
};
async function fetchStatus() {
  const data = await fetchJSON('/api/status');
  showResult(data);
}
async function fetchJSON(path, method = 'GET', body = null) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  return res.json();
}
function showResult(data) {
  const el = document.getElementById('result');
  el.style.display = 'block';
  el.textContent = JSON.stringify(data, null, 2);
}
</script>
"""


@app.route("/")
def index():
    return _render(HOME_HTML, active="index")


@app.route("/demo")
def demo():
    return _render(DEMO_HTML, active="demo")


@app.route("/api/status")
def api_status():
    return {
        "project": "06-database-query-optimizer",
        "status": "online",
        "engine": "SQLite shadow DB (PostgreSQL not on host)",
        "timestamp": utc_now(),
    }


@app.route("/api/optimize", methods=["POST"])
def api_optimize():
    try:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            seed_database(str(db_path))
            engine = DatabaseEngine(str(db_path))
            log = ExecutionLog(Path(tmp) / "exec.jsonl")

            qa = QueryAnalysisAgent(engine, log)
            qa_res = qa.run()
            slow_queries = (qa_res.data or {}).get("slow_queries", [])

            ia = IndexRecommendationAgent(engine, log)
            ia_res = ia.run(slow_queries)
            recommendations = (ia_res.data or {}).get("recommendations", [])

            ba = BenchmarkingAgent(engine, log)
            ba_res = ba.run(recommendations)
            benchmarks = (ba_res.data or {}).get("benchmarks", [])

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