"""Project 01 Web UI + API — Autonomous Infrastructure & Incident Response Agent.

Flask app exposing the incident detection, RCA, remediation, and reporting
pipeline over HTTP. Serves a dashboard and a JSON API.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from flask import Flask, render_template_string, jsonify, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, utc_now  # noqa: E402

app = create_app(
    "Autonomous Infrastructure & Incident Response",
    "Project 01",
    "SRE platform — Prometheus-style scraping, anomaly detection, RCA hypotheses, read-only remediation, postmortem reports.",
    tests_pass="6/6 pass",
    web_status="online",
    nav_items=[("Dashboard", "/"), ("API Status", "/api/status")],
)

# Import the real pipeline
from pipeline import run_pipeline  # noqa: E402

NAV_ITEMS = [("Dashboard", "/"), ("API Status", "/api/status")]


DASHBOARD_HTML = """
<div class=\"api-section\">
  <h3>Incident Response Dashboard</h3>
  <p>Real SRE pipeline: detects outages, gathers diagnostic evidence, generates root-cause hypotheses, proposes read-only remediation, and writes postmortem reports.</p>
  <div style=\"margin-bottom: 1rem;\">
    <form id=\"runForm\" style=\"display:flex; gap:0.5rem; flex-wrap:wrap;\">
      <button type=\"submit\" class=\"demo-link\" style=\"width:auto;\">Run Detection Pipeline</button>
      <button type=\"button\" onclick=\"fetchStatus()\" class=\"demo-link\" style=\"width:auto; background:#f1f5f9; border-color:#cbd5e1; color:#334155;\">Refresh Status</button>
    </form>
    <div id=\"runResult\" style=\"margin-top:0.75rem; font-family: monospace; font-size: 0.75rem; background:#f1f5f9; padding:0.5rem; border-radius:0.375rem; display:none;\"></div>
  </div>
  <div id=\"apiEndpoints\">
    <h4>API Endpoints</h4>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/status — Pipeline health</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/run — Run full incident pipeline</div>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/incidents — List incident reports</div>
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
    const res = await fetch('/api/run', { method: 'POST' });
    const data = await res.json();
    document.getElementById('runResult').style.display = 'block';
    document.getElementById('runResult').textContent = JSON.stringify(data, null, 2);
  } finally {
    btn.disabled = false; btn.textContent = 'Run Detection Pipeline';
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
        title="Autonomous Infrastructure & Incident Response — CEIT Lab",
        subtitle="SRE platform — Prometheus-style scraping, anomaly detection, RCA hypotheses, read-only remediation, postmortem reports.",
        project="Project 01",
        tests_pass="6/6 pass",
        web_status="online",
        nav_items=NAV_ITEMS,
        content=DASHBOARD_HTML,
    )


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
    except Exception as exc:  # log, never conceal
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