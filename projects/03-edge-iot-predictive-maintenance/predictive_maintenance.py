"""Predictive Maintenance Agent — RUL estimate from voltage decay trend."""
from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from agent_runtime import BaseAgent, ToolResult  # noqa: E402

VOLTAGE_FAILURE_THRESHOLD = 3.6  # V below which node is considered failed


class PredictiveMaintenanceAgent(BaseAgent):
    def __init__(self, monitor, log):
        super().__init__("predictive-maintenance", "PredictiveMaintenanceAgent", log)
        self.monitor = monitor
        self.register("estimate_rul", self._tool_estimate_rul)

    def _tool_estimate_rul(self, node_id: str, samples_per_hour: float = 7200.0) -> ToolResult:
        history = self.monitor.history(node_id, n=100)
        volts = [s.get("voltage_v") for s in history if s.get("voltage_v") is not None]
        if len(volts) < 5:
            return ToolResult(ok=True, data={
                "node": node_id, "rul_hours": None, "status": "insufficient data",
            })

        # Linear decay rate: V per sample
        n = len(volts)
        xs = list(range(n))
        x_mean = statistics.mean(xs)
        y_mean = statistics.mean(volts)
        denom = sum((x - x_mean) ** 2 for x in xs)
        if denom == 0:
            decay_per_sample = 0.0
        else:
            decay_per_sample = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, volts)) / denom

        current = volts[-1]
        if decay_per_sample >= 0:
            rul_samples = float("inf")
            status = "stable"
        else:
            rul_samples = max(0.0, (current - VOLTAGE_FAILURE_THRESHOLD) / abs(decay_per_sample))
            status = "maintenance_due" if rul_samples < samples_per_hour * 4 else "watch"

        return ToolResult(ok=True, data={
            "node": node_id,
            "current_voltage_v": round(current, 3),
            "decay_per_sample_v": round(decay_per_sample, 6),
            "rul_samples": round(rul_samples, 1) if rul_samples != float("inf") else None,
            "rul_hours": round(rul_samples / samples_per_hour, 2) if rul_samples != float("inf") else None,
            "status": status,
            "threshold_v": VOLTAGE_FAILURE_THRESHOLD,
        })

    def run(self, node_ids: list[str]) -> dict[str, Any]:
        report: dict[str, Any] = {}
        for nid in node_ids:
            res = self.call_tool("estimate_rul", node_id=nid)
            report[nid] = res.data or {}
        return report