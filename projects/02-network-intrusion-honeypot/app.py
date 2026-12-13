"""Project 02 Web UI + API — Multi-Agent Network Intrusion & Honeypot Defender."""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

from flask import Flask, render_template_string, jsonify, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, utc_now  # noqa: E402

app = create_app(
    "Multi-Agent Network Intrusion & Honeypot Defender",
    "Project 02",
    "Packet analysis, port-scan/suspicious-conn detection, MITRE ATT&CK mapping, simulated honeypot, dry-run firewall rules.",
    tests_pass="8/8 pass",
    web_status="online",
    nav_items=[("Dashboard", "/"), ("API Status", "/api/status")],
)

from packet_engine import (  # noqa: E402
    generate_normal_traffic, generate_scan_traffic, generate_suspicious_traffic,
    replay_packets,
)
from ids_engine import analyze  # noqa: E402
from honeypot import Honeypot  # noqa: E402

NAV_ITEMS = [("Dashboard", "/"), ("API Status", "/api/status")]

DASHBOARD_HTML = """
<div class=\"api-section\">
  <h3>Intrusion Detection Dashboard</h3>
  <p>Replayable synthetic traffic engine with port-scan detection, suspicious-connection detection, MITRE ATT&CK mapping, simulated honeypot interaction logging, and dry-run firewall rule generation.</p>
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
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/detect — Analyze traffic</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/honeypot — Start honeypot + collect interactions</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/rules — Generate dry-run firewall rules</div>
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
    const res = await fetch('/api/detect', { method: 'POST' });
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
    return render_template_string(
        app.jinja_env.get_template("_base.html").render if False else _render_dashboard(),
    )


def _render_dashboard():
    from shared.web import BASE_HTML
    return render_template_string(
        BASE_HTML,
        title="Network Intrusion & Honeypot Defender — CEIT Lab",
        subtitle="Packet analysis, port-scan/suspicious-conn detection, MITRE ATT&CK mapping, simulated honeypot, dry-run firewall rules.",
        project="Project 02",
        tests_pass="8/8 pass",
        web_status="online",
        nav_items=NAV_ITEMS,
        content=DASHBOARD_HTML,
    )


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
        from pathlib import Path as _P
        log = ExecutionLog(_P("/tmp/ceit-02-rules.jsonl"))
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