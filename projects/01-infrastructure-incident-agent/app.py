"""Project 01 — Autonomous Infrastructure & Incident Response Agent.
Full-stack Flask web UI + JSON API over the real SRE pipeline.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, render_page, utc_now  # noqa: E402

app = create_app(
    "Autonomous Infrastructure & Incident Response",
    "Project 01",
    "SRE platform — Prometheus-style scraping, anomaly detection, RCA hypotheses, read-only remediation, postmortem reports.",
    tests_pass="6/6 pass",
    web_status="online",
    disclosure="Metrics/service are simulated; no real Prometheus or production service is contacted. Remediation is proposed, never auto-applied.",
    nav_items=[("Demo", "demo"), ("API", "api")],
)

from pipeline import run_pipeline  # noqa: E402

NAV_ITEMS = [("Demo", "/demo"), ("API Status", "/api/status")]


def _render(content: str, active: str = "index") -> str:
    return render_page(app, content, active=active, nav_items=NAV_ITEMS)


HOME_HTML = """
<div class="api-section">
  <h3>Project 01 — Autonomous Infrastructure & Incident Response</h3>
  <p>Multi-agent SRE platform that detects service outages, correlates Prometheus-style metrics and logs,
  generates root-cause hypotheses, proposes read-only remediation, and produces evidence-backed postmortem reports.</p>
  <div class="tech-stack">
    <span class="tech-tag">Python</span><span class="tech-tag">Prometheus-style scraping</span>
    <span class="tech-tag">Anomaly detection</span><span class="tech-tag">Root-cause analysis</span>
    <span class="tech-tag">Git patches</span><span class="tech-tag">Postmortem reports</span>
  </div>
  <p><strong>Agents:</strong> Triage, Diagnostics, Root-Cause Analysis, Remediation, Incident Reporting.</p>
  <p><strong>Acceptance criteria met:</strong> Simulated service outage is detected, diagnostic evidence gathered,
  plausible cause identified, remediation recommended (read-only), incident report generated.</p>
</div>
<div class="api-section">
  <h3>API Endpoints</h3>
  <div class="endpoint"><span class="method-get">GET</span> /api/status — Pipeline health</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/run — Run full incident pipeline</div>
  <div class="endpoint"><span class="method-get">GET</span> /api/incidents — List incident reports</div>
</div>
"""

DEMO_HTML = """
<div class="demo-box">
  <h3>Incident Response Demo</h3>
  <p>Inject a latency fault into the simulated service, run the full 5-agent pipeline, and view the incident report.</p>
  <form id="runForm" class="demo-form">
    <button type="submit">Run Full Pipeline</button>
    <button type="button" onclick="fetchStatus()">Refresh Status</button>
  </form>
  <div id="result"></div>
</div>
<div class="api-section">
  <h3>Pipeline Phases</h3>
  <ol style="font-size: 0.85rem; color: var(--muted-foreground);">
    <li><strong>Triage</strong> — Scrape metrics, detect anomalies, open incident.</li>
    <li><strong>Diagnostics</strong> — Read-only: tail logs, git history, port check, service state.</li>
    <li><strong>Root-Cause Analysis</strong> — Correlate metrics + logs + git into a hypothesis.</li>
    <li><strong>Remediation</strong> — Propose rollback patch (never auto-applied).</li>
    <li><strong>Reporting</strong> — Write postmortem with timeline and evidence.</li>
  </ol>
</div>
<script>
document.getElementById('runForm').onsubmit = async (e) => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type="submit"]');
  btn.disabled = true; btn.textContent = 'Running...';
  try {
    const res = await fetch('/api/run', { method: 'POST' });
    const data = await res.json();
    showResult(data);
    const ok = data.status === 'incident_handled' || data.status === 'no_incident_detected';
    if (!ok) alert('Pipeline returned: ' + JSON.stringify(data));
  } finally {
    btn.disabled = false; btn.textContent = 'Run Full Pipeline';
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
        "project": "01-infrastructure-incident-agent",
        "status": "online",
        "pipeline": "ready",
        "mode": "read-only (no auto-remediation)",
        "timestamp": utc_now(),
    }


@app.route("/api/run", methods=["POST"])
def api_run():
    try:
        result = run_pipeline(demo_mode=False)
        return result
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/incidents")
def api_incidents():
    try:
        reports_dir = Path(__file__).resolve().parent / "incidents"
        reports = []
        if reports_dir.exists():
            for f in sorted(reports_dir.glob("*.md")):
                reports.append({"file": f.name, "path": str(f)})
        return {"incidents": reports, "count": len(reports)}
    except Exception as exc:
        return {"error": str(exc)}, 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=False)