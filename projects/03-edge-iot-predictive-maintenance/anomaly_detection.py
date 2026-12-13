"""Anomaly Detection Agent — z-score spikes, drift vs baseline, stale data."""
from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from agent_runtime import BaseAgent, ToolResult  # noqa: E402

Z_THRESHOLD = 3.0
STALE_SECONDS = 4.0


class AnomalyDetectionAgent(BaseAgent):
    def __init__(self, monitor, log):
        super().__init__("anomaly-detector", "AnomalyDetectionAgent", log)
        self.monitor = monitor
        # Persistent clean baselines per node: only non-anomalous samples are
        # added, so a later spike is measured against a known-good baseline.
        self.baselines: dict[str, dict] = {}
        self.register("detect", self._tool_detect)

    def _update_baseline(self, node_id: str, sample: dict) -> None:
        base = self.baselines.setdefault(
            node_id, {"vibration_g": [], "temperature_c": [], "voltage_v": []}
        )
        for key in ("vibration_g", "temperature_c", "voltage_v"):
            val = sample.get(key)
            if val is not None:
                base[key].append(val)
                if len(base[key]) > 200:
                    base[key] = base[key][-200:]

    def _tool_detect(self, node_id: str, window: int = 20) -> ToolResult:
        history = self.monitor.history(node_id, window)
        if not history:
            return ToolResult(ok=True, data={"node": node_id, "anomalies": [], "reason": "no data"})

        latest = history[-1]
        anomalies: list[dict] = []

        # Staleness check
        age = time.time() - latest.get("ts", 0)
        if age > STALE_SECONDS:
            anomalies.append({
                "type": "missing_data",
                "severity": "critical",
                "detail": f"no telemetry for {age:.1f}s",
            })

        base = self.baselines.get(node_id)
        if not base or all(len(v) == 0 for v in base.values()):
            # First detection: establish clean baseline from all available
            # history (assumes the node starts healthy).
            base = self.baselines.setdefault(
                node_id, {"vibration_g": [], "temperature_c": [], "voltage_v": []}
            )
            for s in history:
                self._update_baseline(node_id, s)
            base = self.baselines[node_id]
        if base:
            for key in ("vibration_g", "temperature_c", "voltage_v"):
                values = base[key]
                if len(values) < 3:
                    continue
                mean = statistics.mean(values)
                stdev = statistics.pstdev(values)
                current = latest.get(key)
                if current is None or stdev == 0:
                    continue
                z = abs(current - mean) / stdev
                if z > Z_THRESHOLD:
                    anomalies.append({
                        "type": "spike",
                        "metric": key,
                        "severity": "warning",
                        "detail": f"{key}={current:.3f} is {z:.1f} sigma from baseline mean {mean:.3f}",
                    })

            # Voltage drift vs baseline mean
            v_base = base.get("voltage_v", [])
            if len(v_base) >= 3:
                v_mean = statistics.mean(v_base)
                current_v = latest.get("voltage_v")
                if current_v is not None and (v_mean - current_v) > 0.5:
                    anomalies.append({
                        "type": "drift",
                        "metric": "voltage_v",
                        "severity": "warning",
                        "detail": f"voltage {current_v:.2f}V is {v_mean - current_v:.2f}V below baseline {v_mean:.2f}V",
                    })

        # Add non-anomalous latest sample to baseline (keeps baseline clean).
        if not anomalies:
            self._update_baseline(node_id, latest)

        return ToolResult(ok=True, data={"node": node_id, "anomalies": anomalies, "latest": latest})

    def run(self, node_ids: list[str]) -> dict[str, Any]:
        report: dict[str, Any] = {}
        for nid in node_ids:
            res = self.call_tool("detect", node_id=nid)
            report[nid] = res.data or {}
        return report