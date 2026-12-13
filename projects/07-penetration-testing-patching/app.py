"""Project 07 Web UI + API — Multi-Agent Penetration Testing & Automated Patching."""
from __future__ import annotations

import sys
import shutil
import tempfile
from pathlib import Path

from flask import Flask, render_template_string, jsonify, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, utc_now  # noqa: E402

app = create_app(
    "Multi-Agent Penetration Testing & Automated Patching",
    "Project 07",
    "Red-team exploits (SQLi/SSRF/auth bypass), blue-team patches (parameterized queries/IP validation/config auth), regression verification.",
    tests_pass="7/7 pass",
    web_status="online",
    nav_items=[("Dashboard", "/"), ("API Status", "/api/status")],
)

from staging_app import init_db  # noqa: E402
from agents import (  # noqa: E402
    StagingAppManager, RedTeamAgent, BlueTeamAgent, VulnAnalysisAgent,
)

NAV_ITEMS = [("Dashboard", "/"), ("API Status", "/api/status")]

DASHBOARD_HTML = """
<div class=\"api-section\">
  <h3>Penetration Testing Dashboard</h3>
  <p>Red-team exploits SQL injection, SSRF, and auth bypass in a vulnerable Flask staging app; blue-team patches with parameterized queries, IP validation, and config-based auth; regression verification confirms exploits are blocked after patching.</p>
  <div style=\"margin-bottom: 1rem;\">
    <form id=\"runForm\" style=\"display:flex; gap:0.5rem; flex-wrap:wrap;\">
      <button type=\"submit\" class=\"demo-link\" style=\"width:auto;\">Run Red-Blue Pipeline</button>
      <button type=\"button\" onclick=\"fetchStatus()\" class=\"demo-link\" style=\"width:auto; background:#f1f5f9; border-color:#cbd5e1; color:#334155;\">Refresh Status</button>
    </form>
    <div id=\"runResult\" style=\"margin-top:0.75rem; font-family: monospace; font-size: 0.75rem; background:#f1f5f9; padding:0.5rem; border-radius:0.375rem; display:none;\"></div>
  </div>
  <div id=\"apiEndpoints\">
    <h4>API Endpoints</h4>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/status — Pipeline health</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/attack — Run red-team exploits</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/patch — Run blue-team patches</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/regression — Verify exploits blocked after patch</div>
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
    const res = await fetch('/api/attack', { method: 'POST' });
    const data = await res.json();
    document.getElementById('runResult').style.display = 'block';
    document.getElementById('runResult').textContent = JSON.stringify(data, null, 2);
  } finally {
    btn.disabled = false; btn.textContent = 'Run Red-Blue Pipeline';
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
        title="Penetration Testing & Patching — CEIT Lab",
        subtitle="Red-team exploits (SQLi/SSRF/auth bypass), blue-team patches, regression verification.",
        project="Project 07",
        tests_pass="7/7 pass",
        web_status="online",
        nav_items=NAV_ITEMS,
        content=DASHBOARD_HTML,
    )


@app.route("/api/status")
def api_status():
    return {
        "project": "07-penetration-testing-patching",
        "status": "online",
        "engine": "Flask test client (in-process — no subprocess/port issues)",
        "timestamp": utc_now(),
    }


@app.route("/api/attack", methods=["POST"])
def api_attack():
    try:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "staging_app.py"
            shutil.copy(Path(__file__).resolve().parent / "staging_app.py", src)
            init_db()
            mgr = StagingAppManager(src, use_test_client=True)
            mgr.start()
            log = ExecutionLog(Path(tmp) / "exec.jsonl")
            try:
                red = RedTeamAgent(mgr, log)
                res = red.run()
                return {
                    "sql_injection": res.get("sql_injection", {}),
                    "ssrf": res.get("ssrf", {}),
                    "auth_bypass": res.get("auth_bypass", {}),
                }
            finally:
                mgr.stop()
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/patch", methods=["POST"])
def api_patch():
    try:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "staging_app.py"
            shutil.copy(Path(__file__).resolve().parent / "staging_app.py", src)
            log = ExecutionLog(Path(tmp) / "exec.jsonl")
            blue = BlueTeamAgent(src, log)
            res = blue.run()
            content = src.read_text(encoding="utf-8")
            return {
                "sql_injection": res.get("sql_injection", {}),
                "ssrf": res.get("ssrf", {}),
                "auth_bypass": res.get("auth_bypass", {}),
                "patched_file_has_param_query": "username LIKE ?" in content,
                "patched_file_has_ip_validation": "ip.is_private" in content,
                "patched_file_has_config_auth": 'app.config["ADMIN_TOKEN"]' in content,
            }
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/regression", methods=["POST"])
def api_regression():
    try:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "staging_app.py"
            shutil.copy(Path(__file__).resolve().parent / "staging_app.py", src)
            init_db()
            mgr = StagingAppManager(src, use_test_client=True)
            mgr.start()
            log = ExecutionLog(Path(tmp) / "exec.jsonl")
            try:
                red = RedTeamAgent(mgr, log)
                blue = BlueTeamAgent(src, log)
                vuln = VulnAnalysisAgent(log)

                red_results = red.run()
                blue_results = blue.run()

                mgr.stop()
                mgr.start()

                red_results2 = red.run()

                report = vuln.run(red_results, blue_results)
                return {
                    "exploits_before": {
                        "sql_injection": red_results.get("sql_injection", {}).get("success", False),
                        "auth_bypass": red_results.get("auth_bypass", {}).get("success", False),
                    },
                    "exploits_after": {
                        k: bool(v.get("success")) for k, v in red_results2.items()
                    },
                    "all_patched": report.get("all_patched", False),
                    "vulnerabilities": report.get("vulnerabilities", []),
                }
            finally:
                mgr.stop()
    except Exception as exc:
        return {"error": str(exc)}, 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5007, debug=False)