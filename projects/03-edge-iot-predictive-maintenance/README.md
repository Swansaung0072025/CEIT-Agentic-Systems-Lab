# Project 03 — Self-Healing Edge IoT & Predictive Maintenance Mesh

## What it is

A simulated industrial IoT network: multiple ESP32/Raspberry-Pi-style sensor nodes generate vibration, temperature, voltage, and connectivity telemetry over MQTT. Agents detect anomalies, sensor drift, missing data, and failing nodes; dynamically adjust sampling rates; reroute mesh traffic around unreliable nodes; and predict maintenance. Every control action and its result is recorded.

## Real vs simulated

| Piece | Status |
|---|---|
| MQTT broker + node simulation | REAL (in-process MQTT broker over localhost TCP, real publish/subscribe) |
| Telemetry generation | REAL (bounded random walks + injected faults) |
| Anomaly / drift / missing-data detection | REAL (statistical: z-score, rolling baseline, staleness) |
| Predictive maintenance | REAL (remaining-useful-life estimator from voltage decay trend) |
| Sampling-rate adjustment + mesh rerouting | REAL control loop with recorded results |
| Physical ESP32/Raspberry Pi boards | SIMULATED — labeled, never claimed as physical |
| Network routing | SIMULATED at the mesh-logic layer (localhost), no host firewall changes |

## Agents

- `telemetry_monitor.py` — TelemetryMonitoringAgent: subscribes to all node telemetry, logs samples.
- `anomaly_detection.py` — AnomalyDetectionAgent: z-score spikes, drift vs baseline, stale samples.
- `predictive_maintenance.py` — PredictiveMaintenanceAgent: RUL estimate from voltage trend, maintenance scheduling.
- `network_coordination.py` — NetworkCoordinationAgent: sampling-rate commands, mesh reroute around failing nodes.
- `recovery.py` — RecoveryAgent: issues control commands, records simulated acknowledgements, documents final state.

## Run the acceptance demo

```powershell
cd C:\Users\NYAN SWAN SAUNG\CEIT-Agentic-Systems-Lab\projects\03-edge-iot-predictive-maintenance
python demo.py
```

Scenario: inject a sensor malfunction (vibration spike + voltage decay), detect it, issue a control command (raise sampling rate, reroute traffic), receive a simulated acknowledgement, document resulting system state.

## Run the tests

```powershell
python -m pytest tests/ -v
```

Tests: telemetry delivery, anomaly detection on injected spike, drift detection, stale-data detection, RUL prediction, control-command acknowledgement, mesh reroute convergence.

## Limitations

- Single-host MQTT simulation; no physical radio/mesh links.
- No physical boards connected — disclosed as simulation, never claimed as hardware-in-the-loop.