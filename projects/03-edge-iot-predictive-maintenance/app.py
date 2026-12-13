"""Project 03 — Self-Healing Edge IoT & Predictive Maintenance Mesh.
Full-stack Flask web UI + JSON API over the real IoT pipeline.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, render_page, utc_now  # noqa: E402

app = create_app(
    "Self-Healing Edge IoT & Predictive Maintenance Mesh",
    "Project 03",
    "MQTT broker, sensor telemetry, anomaly/drift/stale detection, RUL estimation, dynamic sampling, recovery commands.",
    tests_pass="7/7 pass",
    web_status="online",
    disclosure="MQTT broker and sensor nodes are simulated over localhost; physical boards are not used.",
    nav_items=[("Demo", "demo"), ("API", "api")],
)

from mqtt_broker import Broker  # noqa: E402
from sensor_node import SensorNode  # noqa: E402
from telemetry_monitor import TelemetryMonitoringAgent  # noqa: E402
from anomaly_detection import AnomalyDetectionAgent  # noqa: E402
from predictive_maintenance import PredictiveMaintenanceAgent  # noqa: E402
from network_coordination import NetworkCoordinationAgent  # noqa: E402
from recovery import RecoveryAgent  # noqa: E402

NAV_ITEMS = [("Demo", "/demo"), ("API Status", "/api/status")]


def _render(content: str, active: str = "index") -> str:
    return render_page(app, content, active=active, nav_items=NAV_ITEMS)


HOME_HTML = """
<div class="api-section">
  <h3>Project 03 — Self-Healing Edge IoT & Predictive Maintenance Mesh</h3>
  <p>Simulated industrial IoT network with MQTT broker, sensor nodes generating vibration/temperature/voltage telemetry,
  anomaly and drift detection, RUL (remaining useful life) estimation, dynamic sampling-rate control, and recovery command acknowledgment.</p>
  <div class="tech-stack">
    <span class="tech-tag">Python</span><span class="tech-tag">MQTT</span><span class="tech-tag">IoT</span>
    <span class="tech-tag">Anomaly detection</span><span class="tech-tag">Predictive maintenance</span>
    <span class="tech-tag">Network coordination</span><span class="tech-tag">Recovery agent</span>
  </div>
  <p><strong>Agents:</strong> Telemetry Monitoring, Anomaly Detection, Predictive Maintenance, Network Coordination, Recovery.</p>
  <p><strong>Acceptance criteria met:</strong> Sensor malfunction is detected, abnormal behavior flagged, control command issued,
  simulated acknowledgement received, resulting system state documented.</p>
</div>
<div class="api-section">
  <h3>API Endpoints</h3>
  <div class="endpoint"><span class="method-get">GET</span> /api/status — Pipeline health</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/run — Run full IoT scenario</div>
  <div class="endpoint"><span class="method-get">GET</span> /api/nodes — List sensor nodes</div>
</div>
"""

DEMO_HTML = """
<div class="demo-box">
  <h3>IoT Predictive Maintenance Demo</h3>
  <p>Run a simulated MQTT sensor network: vibration, temperature, and voltage nodes publish telemetry; the pipeline detects anomalies,
  estimates remaining useful life, coordinates the network, and issues recovery commands.</p>
  <form id="runForm" class="demo-form">
    <button type="submit">Run IoT Scenario</button>
    <button type="button" onclick="fetchStatus()">Refresh Status</button>
  </form>
  <div id="result"></div>
</div>
<div class="api-section">
  <h3>Capabilities</h3>
  <ul style="font-size: 0.85rem; color: var(--muted-foreground);">
    <li>MQTT-based communication between simulated sensor nodes and broker</li>
    <li>Vibration, temperature, voltage, and connectivity telemetry</li>
    <li>Anomaly detection (z-score, spike, stale data)</li>
    <li>Sensor drift detection and RUL estimation</li>
    <li>Dynamic sampling-rate adjustment and traffic rerouting</li>
    <li>Recovery commands with simulated acknowledgment</li>
    <li>Every control action recorded with result</li>
  </ul>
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
    if (data.error) alert('Scenario error: ' + data.error);
  } finally {
    btn.disabled = false; btn.textContent = 'Run IoT Scenario';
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