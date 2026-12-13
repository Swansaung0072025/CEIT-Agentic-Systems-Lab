"""Telemetry Monitoring Agent — subscribes to all node telemetry, logs samples."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from agent_runtime import BaseAgent, ToolResult  # noqa: E402


class TelemetryMonitoringAgent(BaseAgent):
    def __init__(self, broker, log, data_dir: Path):
        super().__init__("telemetry-monitor", "TelemetryMonitoringAgent", log)
        self.broker = broker
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.samples: dict[str, list[dict]] = {}
        self.register("subscribe_all", ToolResult)  # placeholder, not used directly
        self.broker.subscribe("telemetry/#", self._on_telemetry)

    def _on_telemetry(self, topic: str, payload: dict) -> None:
        node_id = payload.get("node_id", topic.split("/")[-1])
        with self.lock:
            self.samples.setdefault(node_id, []).append(dict(payload))
        # keep only the last 2000 samples per node in memory
        with self.lock:
            if len(self.samples[node_id]) > 2000:
                self.samples[node_id] = self.samples[node_id][-2000:]

    @property
    def lock(self):
        return self.broker.lock

    def latest(self, node_id: str) -> dict | None:
        with self.lock:
            arr = self.samples.get(node_id)
        if not arr:
            return None
        return arr[-1]

    def history(self, node_id: str, n: int = 50) -> list[dict]:
        with self.lock:
            return list(self.samples.get(node_id, [])[-n:])

    def run(self, node_ids: list[str], duration_s: float = 10.0) -> dict[str, Any]:
        # Subscription already active; just observe for the duration.
        time.sleep(duration_s)
        return {
            "nodes": node_ids,
            "sample_counts": {n: len(self.history(n)) for n in node_ids},
        }