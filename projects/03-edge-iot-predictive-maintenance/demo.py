"""End-to-end demo for Project 03.

Scenario (acceptance criteria):
  1. Start broker + 3 sensor nodes; baseline telemetry flows.
  2. Inject a sensor malfunction (vibration spike + voltage decay) on node-2.
  3. Anomaly detector flags the spike + drift; predictive maintenance flags RUL.
  4. Recovery agent issues control commands: raise sampling rate, reroute via backup.
  5. Node-2 acknowledges; resulting state documented.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from shared.agent_runtime import ExecutionLog  # noqa: E402

from mqtt_broker import Broker  # noqa: E402
from sensor_node import SensorNode, inject_fault  # noqa: E402
from telemetry_monitor import TelemetryMonitoringAgent  # noqa: E402
from anomaly_detection import AnomalyDetectionAgent  # noqa: E402
from predictive_maintenance import PredictiveMaintenanceAgent  # noqa: E402
from network_coordination import NetworkCoordinationAgent  # noqa: E402
from recovery import RecoveryAgent  # noqa: E402


def main() -> None:
    broker = Broker()
    broker.start()
    time.sleep(0.3)

    data_dir = Path(__file__).resolve().parent / ".demo-state"
    data_dir.mkdir(parents=True, exist_ok=True)

    nodes = {
        "node-1": SensorNode("node-1", broker, data_dir=data_dir),
        "node-2": SensorNode("node-2", broker, data_dir=data_dir),
        "node-3": SensorNode("node-3", broker, data_dir=data_dir),
    }
    for nid, node in nodes.items():
        node.start()
    time.sleep(0.6)  # let baseline telemetry flow

    log = ExecutionLog(data_dir / "exec.jsonl")

    monitor = TelemetryMonitoringAgent(broker, log, data_dir)
    anomaly = AnomalyDetectionAgent(monitor, log)
    maintenance = PredictiveMaintenanceAgent(monitor, log)
    coordinator = NetworkCoordinationAgent(nodes, log)
    recovery = RecoveryAgent(nodes, monitor, coordinator, log, data_dir)

    try:
        # 2. Let baseline telemetry flow; establish clean anomaly baseline.
        time.sleep(2.0)  # need >=3 samples for stdev-based detection
        det_report = anomaly.run(["node-1", "node-2", "node-3"])
        print("[demo] baseline established, no anomalies expected")

        # 3. Inject malfunction on node-2 and detect.
        inject_fault(nodes["node-2"], "vibration_spike", spike_g=0.15)
        inject_fault(nodes["node-2"], "voltage_decay", v_per_sample=0.1)
        print("[demo] fault injected on node-2 (vibration spike + voltage decay)")
        time.sleep(3.0)  # let faulty telemetry flow (enough samples for RUL)

        det_report = anomaly.run(["node-1", "node-2", "node-3"])
        print(json.dumps(det_report, indent=2))
        maint_report = maintenance.run(["node-1", "node-2", "node-3"])
        print(json.dumps(maint_report, indent=2))

        n2_anomalies = det_report["node-2"].get("anomalies", [])
        assert any(a["type"] == "spike" for a in n2_anomalies), "vibration spike not detected"
        assert any(a["type"] == "drift" for a in n2_anomalies), "voltage drift not detected"
        n2_maint = maint_report["node-2"]
        assert n2_maint["status"] in ("watch", "maintenance_due"), "no RUL assessment"
        print("[demo] anomaly + drift detected on node-2; RUL assessed")

        # 4. Recovery: raise sampling rate, reroute via backup mesh.
        cmd_results = recovery.run([
            {"id": "raise_rate", "node": "node-2", "action": "set_sample_rate", "value": 200.0},
            {"id": "reroute", "node": "node-2", "action": "reroute", "via": "backup"},
        ])
        print(json.dumps(cmd_results, indent=2))
        assert cmd_results["raise_rate"].get("acknowledged"), "sampling command not acknowledged"
        assert cmd_results["reroute"].get("acknowledged"), "reroute not acknowledged"
        time.sleep(0.6)  # let new telemetry confirm

        # 5. Document resulting state.
        final = recovery.document_state()
        print(json.dumps(final, indent=2))

        n2 = nodes["node-2"]
        assert n2.sample_interval_ms == 200.0, "sampling rate not adjusted"
        assert n2.routed_via == "backup", "traffic not rerouted"
        assert len(n2.acks) == 2, "acknowledgements not recorded"

        # node-1 and node-3 remain healthy
        for nid in ("node-1", "node-3"):
            st = monitor.latest(nid)
            assert st is not None and st.get("online"), f"{nid} not healthy"

        print("[demo] PASS — malfunction detected, control commands acknowledged, state documented")
    finally:
        for node in nodes.values():
            node.stop()
        broker.stop()


if __name__ == "__main__":
    main()