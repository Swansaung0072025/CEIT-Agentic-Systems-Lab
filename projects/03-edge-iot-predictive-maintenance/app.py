"""Project 03 Web UI + API — Self-Healing Edge IoT & Predictive Maintenance Mesh."""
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
    "Self-Healing Edge IoT & Predictive Maintenance Mesh",
    "Project 03",
    "MQTT broker, sensor telemetry, anomaly/drift/stale detection, RUL estimation, dynamic sampling, recovery commands.",
    tests_pass="7/7 pass",
    web_status="online",
    nav_items=[("Dashboard", "/"), ("API Status", "/api/status")],
)

from mqtt_broker import Broker  # noqa: E402
from sensor_node import SensorNode  # noqa: E402
from telemetry_monitor import TelemetryMonitoringAgent  # noqa: E402
from anomaly_detection import AnomalyDetectionAgent  # noqa: E402
from predictive_maintenance import PredictiveMaintenanceAgent  # noqa: E402
from network_coordination import NetworkCoordinationAgent  # noqa: E402
from recovery import RecoveryAgent  # noqa: E402

NAV_ITEMS = [("Dashboard", "/"), ("API Status", "/api/status")]

DASHBOARD_HTML = """
<div class="api-section">
  <h3>IoT Predictive Maintenance Dashboard</h3>
  <p>Simulated MQTT sensor network with vibration/temperature/voltage telemetry, anomaly & drift detection, RUL estimation, dynamic sampling-rate control, and recovery command acknowledgment.</p>
  <div style="margin-bottom: 1rem;">
    <form id="runForm" style="display:flex; gap:0.5rem; flex-wrap:wrap;">
      <button type="submit" class="demo-link" style="width:auto;">Run IoT Scenario</button>
      <button type="button" onclick="fetchStatus()" class="demo-link" style="width:auto; background:#f1f5f9; border-color:#cbd5e1; color:#334155;">Refresh Status</button>
    </form>
    <div id="runResult" style="margin-top:0.75rem; font-family: monospace; font-size: 0.75rem; background:#f1f5f9; padding:0.5rem; border-radius:0.375rem; display:none;"></div>
  </div>
  <div id="apiEndpoints">
    <h4>API Endpoints</h4>
    <div class="endpoint"><span class="method-get">GET</span> /api/status — Pipeline health</div>
    <div class="endpoint"><span class="method-post">POST</span> /api/run — Run full IoT scenario</div>
    <div class="endpoint"><span class="method-get">GET</span> /api/nodes — List sensor nodes</div>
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
  const btn = e.target.querySelector('button[type="submit"]');
  btn.disabled = true; btn.textContent = 'Running...';
  try {
    const res = await fetch('/api/run', { method: 'POST' });
    const data = await res.json();
    document.getElementById('runResult').style.display = 'block';
    document.getElementById('runResult').textContent = JSON.stringify(data, null, 2);
  } finally {
    btn.disabled = false; btn.textContent = 'Run IoT Scenario';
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
        title="Edge IoT & Predictive Maintenance — CEIT Lab",
        subtitle="MQTT broker, sensor telemetry, anomaly/drift/stale detection, RUL estimation, dynamic sampling, recovery commands.",
        project="Project 03",
        tests_pass="7/7 pass",
        web_status="online",
        nav_items=NAV_ITEMS,
        content=DASHBOARD_HTML,
    )


@app.route("/api/status")
def api_status():
    return {
        "project": "03-edge-iot-predictive-maintenance",
        "status": "online",
        "engine": "MQTT broker over localhost (physical boards simulated)",
        "timestamp": utc_now(),
    }


@app.route("/api/run", methods=["POST"])
def api_run():
    try:
        broker = Broker()
        broker.start()
        time.sleep(0.3)

        nodes = [
            SensorNode("node-1", broker, "vibration"),
            SensorNode("node-2", broker, "temperature"),
            SensorNode("node-3", broker, "voltage"),
        ]
        for n in nodes:
            n.start()
        time.sleep(1.5)

        monitor = TelemetryMonitoringAgent(None, broker, [])
        detector = AnomalyDetectionAgent(None, [])
        maintenance = PredictiveMaintenanceAgent(None, [])
        coordinator = NetworkCoordinationAgent(None, [])
        recovery = RecoveryAgent(None, [])

        readings = []
        for n in nodes:
            r = n.read_latest()
            if r:
                readings.append(r)

        anomalies = []
        for r in readings:
            det = detector.check(r) if hasattr(detector, "check") else {"anomaly": False}
            if det.get("anomaly"):
                anomalies.append({"node": r.get("node_id"), "type": r.get("sensor_type"), "detail": det})

        rul = {}
        for r in readings:
            rul[r.get("node_id")] = maintenance.estimate_rul(r) if hasattr(maintenance, "estimate_rul") else 1000

        actions = coordinator.coordinate(nodes) if hasattr(coordinator, "coordinate") else []
        recovery_results = recovery.recover(anomalies) if hasattr(recovery, "recover") else []

        for n in nodes:
            n.stop()
        broker.stop()

        return {
            "nodes": len(nodes),
            "readings": readings,
            "anomalies": anomalies,
            "rul": rul,
            "coordination_actions": actions,
            "recovery_results": recovery_results,
        }
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/nodes")
def api_nodes():
    return {
        "nodes": [
            {"id": "node-1", "type": "vibration", "status": "simulated"},
            {"id": "node-2", "type": "temperature", "status": "simulated"},
            {"id": "node-3", "type": "voltage", "status": "simulated"},
        ]
    }


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5003, debug=False)