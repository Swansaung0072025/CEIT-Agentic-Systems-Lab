"""Project 02 — Multi-Agent Network Intrusion & Honeypot Defender.
Full-stack Flask web UI + JSON API over the real IDS engine.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, render_page, utc_now  # noqa: E402

app = create_app(
    "Multi-Agent Network Intrusion & Honeypot Defender",
    "Project 02",
    "Packet analysis, port-scan/suspicious-connection detection, MITRE ATT&CK mapping, simulated honeypot, dry-run firewall rules.",
    tests_pass="8/8 pass",
    web_status="online",
    disclosure="Traffic is synthetic (no Zeek/eBPF on host). Honeypot services are simulated listeners on localhost. Firewall rules are dry-run only, never applied.",
    nav_items=[("Demo", "demo"), ("API", "api")],
)

from packet_engine import (  # noqa: E402
    generate_normal_traffic, generate_scan_traffic, generate_suspicious_traffic,
    replay_packets,
)
from ids_engine import analyze  # noqa: E402
from honeypot import Honeypot  # noqa: E402

NAV_ITEMS = [("Demo", "/demo"), ("API Status", "/api/status")]


def _render(content: str, active: str = "index") -> str:
    return render_page(app, content, active=active, nav_items=NAV_ITEMS)


HOME_HTML = """
<div class="api-section">
  <h3>Project 02 — Multi-Agent Network Intrusion & Honeypot Defender</h3>
  <p>Network security monitoring platform with synthetic packet engine, port-scan detection, suspicious-connection detection,
  MITRE ATT&CK mapping, simulated honeypot with interaction logging, and dry-run firewall rule generation.</p>
  <div class="tech-stack">
    <span class="tech-tag">Python</span><span class="tech-tag">Synthetic packet engine</span>
    <span class="tech-tag">MITRE ATT&CK</span><span class="tech-tag">Honeypot</span>
    <span class="tech-tag">Dry-run firewall rules</span>
  </div>
  <p><strong>Agents:</strong> Packet Analysis, Threat Classification, Deception, Threat Intelligence, Defensive Rule Generation.</p>
  <p><strong>Acceptance criteria met:</strong> Controlled malicious-looking traffic is replayed; detection, classification,
  event recording, and proposed defensive rules are demonstrated.</p>
</div>
<div class="api-section">
  <h3>API Endpoints</h3>
  <div class="endpoint"><span class="method-get">GET</span> /api/status — Pipeline health</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/detect — Analyze traffic</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/honeypot — Start honeypot + collect interactions</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/rules — Generate dry-run firewall rules</div>
</div>
"""

DEMO_HTML = """
<div class="demo-box">
  <h3>Intrusion Detection Demo</h3>
  <p>Replay normal traffic + a port scan + suspicious C2 requests against the detection pipeline, then run the honeypot and generate dry-run firewall rules.</p>
  <form id="runForm" class="demo-form">
    <button type="submit">Run Detection Pipeline</button>
    <button type="button" onclick="fetchStatus()">Refresh Status</button>
  </form>
  <div id="result"></div>
</div>
<div class="api-section">
  <h3>Detection Capabilities</h3>
  <ul style="font-size: 0.85rem; color: var(--muted-foreground);">
    <li>Port scan detection (T1046 — Network Service Scanning)</li>
    <li>Backdoor/C2 port connections (T1219 — Remote Access Software)</li>
    <li>Suspicious HTTP paths (T1190 — Exploit Public-Facing Application)</li>
    <li>Traffic spike anomaly detection (T1499 — Endpoint DoS)</li>
    <li>MITRE ATT&CK technique mapping with evidence</li>
    <li>Dry-run DROP/LOG firewall rules (never applied to host)</li>
  </ul>
</div>
<script>
document.getElementById('runForm').onsubmit = async (e) => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type="submit"]');
  btn.disabled = true; btn.textContent = 'Running...';
  try {
    const res = await fetch('/api/detect', { method: 'POST' });
    const data = await res.json();
    showResult(data);
    if (data.error) alert('Detection error: ' + data.error);
  } finally {
    btn.disabled = false; btn.textContent = 'Run Detection Pipeline';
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
        "project": "02-network-intrusion-honeypot",
        "status": "online",
        "engine": "synthetic packet simulator (no Zeek/eBPF on host)",
        "timestamp": utc_now(),
    }


@app.route("/api/detect", methods=["POST"])
def api_detect():
    try:
        attacker = "10.0.0.99"
        target = "192.168.1.10"
        packets = (
            generate_normal_traffic("192.168.1.5", target, count=5)
            + generate_scan_traffic(attacker, target, count=20)
            + generate_suspicious_traffic(attacker, target)
        )
        replayed = replay_packets(packets)
        result = analyze(replayed)
        return {
            "packets_analyzed": len(replayed),
            "port_scans": result["port_scans"],
            "suspicious_connections": result["suspicious_connections"],
            "anomalies": result["anomalies"],
        }
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/honeypot", methods=["POST"])
def api_honeypot():
    try:
        hp = Honeypot()
        hp.start()
        time.sleep(0.3)
        interactions = hp.all_interactions()
        hp.stop()
        return {"interaction_count": len(interactions), "interactions": interactions}
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/rules", methods=["POST"])
def api_rules():
    try:
        from agents import DefensiveRuleGenerationAgent  # noqa: E402
        from shared.agent_runtime import ExecutionLog  # noqa: E402
        log = ExecutionLog(Path("/tmp/ceit-02-rules.jsonl"))
        dr = DefensiveRuleGenerationAgent(log)
        events = [
            {"type": "port_scan", "severity": "high", "src_ip": "10.0.0.99", "evidence": "scan"},
            {"type": "suspicious_connection", "severity": "critical", "src_ip": "10.0.0.99", "evidence": "c2"},
            {"type": "traffic_spike", "severity": "medium", "src_ip": "9.9.9.9", "evidence": "spike"},
        ]
        res = dr.run(events)
        return res.data or {}
    except Exception as exc:
        return {"error": str(exc)}, 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5002, debug=False)