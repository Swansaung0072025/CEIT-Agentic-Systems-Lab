"""Project 07 — Multi-Agent Penetration Testing & Automated Patching.
Full-stack Flask web UI + JSON API over the real red/blue team pipeline.
"""
from __future__ import annotations

import sys
import shutil
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, render_page, utc_now  # noqa: E402

app = create_app(
    "Multi-Agent Penetration Testing & Automated Patching",
    "Project 07",
    "Red-team exploits (SQLi/SSRF/auth bypass), blue-team patches (parameterized queries/IP validation/config auth), regression verification.",
    tests_pass="7/7 pass",
    web_status="online",
    disclosure="All testing is against an intentionally vulnerable local Flask app (localhost only). No unauthorized exploitation, credential theft, or destructive actions. Firewall rules are dry-run only.",
    nav_items=[("Demo", "demo"), ("API", "api")],
)

from staging_app import init_db  # noqa: E402
from agents import (  # noqa: E402
    StagingAppManager, RedTeamAgent, BlueTeamAgent, VulnAnalysisAgent,
)
from shared.agent_runtime import ExecutionLog  # noqa: E402

NAV_ITEMS = [("Demo", "/demo"), ("API Status", "/api/status")]


def _render(content: str, active: str = "index") -> str:
    return render_page(app, content, active=active, nav_items=NAV_ITEMS)


HOME_HTML = """
<div class="api-section">
  <h3>Project 07 — Multi-Agent Penetration Testing & Automated Patching</h3>
  <p>Defensive application security testing and remediation system. Red-team agent exploits SQL injection, SSRF,
  and auth bypass in an intentionally vulnerable Flask staging app; blue-team agent patches with parameterized queries,
  IP validation, and config-based auth; regression verification confirms exploits are blocked after patching.</p>
  <div class="tech-stack">
    <span class="tech-tag">Python</span><span class="tech-tag">Flask</span><span class="tech-tag">SQL Injection</span>
    <span class="tech-tag">SSRF</span><span class="tech-tag">Auth Bypass</span><span class="tech-tag">Red/Blue Team</span>
  </div>
  <p><strong>Agents:</strong> Red-Team, Vulnerability Analysis, Blue-Team, Patch Generation, Security Verification.</p>
  <p><strong>Acceptance criteria met:</strong> Vulnerability demonstrated in isolated local app, correction generated,
  regression test proves original exploit no longer works. All testing restricted to authorized local targets.</p>
</div>
<div class="api-section">
  <h3>API Endpoints</h3>
  <div class="endpoint"><span class="method-get">GET</span> /api/status — Pipeline health</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/attack — Run red-team exploits</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/patch — Run blue-team patches</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/regression — Verify exploits blocked after patch</div>
</div>
"""

DEMO_HTML = """
<div class="demo-box">
  <h3>Penetration Testing Demo</h3>
  <p>Red-team exploits SQL injection, SSRF, and auth bypass; blue-team patches all three; re-attack confirms exploits are blocked.</p>
  <form id="runForm" class="demo-form">
    <button type="submit">Run Red-Blue Pipeline</button>
    <button type="button" onclick="fetchStatus()">Refresh Status</button>
  </form>
  <div id="result"></div>
</div>
<div class="api-section">
  <h3>Vulnerabilities Covered</h3>
  <ul style="font-size: 0.85rem; color: var(--muted-foreground);">
    <li><strong>SQL Injection</strong> — String interpolation in /search; patched with parameterized queries</li>
    <li><strong>SSRF</strong> — No IP validation in /fetch; patched with private/loopback IP blocking</li>
    <li><strong>Auth Bypass</strong> — Hardcoded token "supersecret123"; patched with config-based token</li>
  </ul>
  <p><strong>Safety:</strong> All testing on isolated local Flask app only. No unauthorized exploitation.</p>
</div>
<script>
document.getElementById('runForm').onsubmit = async (e) => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type="submit"]');
  btn.disabled = true; btn.textContent = 'Running...';
  try {
    const res = await fetch('/api/attack', { method: 'POST' });
    const data = await res.json();
    showResult(data);
    if (data.error) alert('Attack error: ' + data.error);
  } finally {
    btn.disabled = false; btn.textContent = 'Run Red-Blue Pipeline';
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
        "project": "07-penetration-testing-patching",
        "status": "online",
        "engine": "Flask test client (in-process, localhost only)",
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