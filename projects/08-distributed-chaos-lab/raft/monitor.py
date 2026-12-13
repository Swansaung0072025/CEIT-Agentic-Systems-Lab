"""Cluster Monitoring Agent for Project 08.

Polls every node's state on a tick and records role/term/leader transitions.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))
from agent_runtime import BaseAgent, ToolResult  # noqa: E402


class ClusterMonitoringAgent(BaseAgent):
    def __init__(self, cluster, log, tick: float = 0.25):
        super().__init__("monitor-agent", "ClusterMonitoringAgent", log)
        self.cluster = cluster
        self.tick = tick
        self.transitions: list[dict] = []
        self.last_state: dict[str, dict] = {}
        self.register("poll", self._tool_poll)

    def _tool_poll(self) -> ToolResult:
        snap: dict[str, dict] = {}
        for node_id in list(self.cluster.processes):
            st = self.cluster.state(node_id)
            snap[node_id] = st or {"alive": self.cluster.is_alive(node_id)}
            prev = self.last_state.get(node_id)
            if st and prev:
                for key in ("role", "term", "leader", "commit_index"):
                    if prev.get(key) != st.get(key):
                        self.transitions.append({
                            "ts": time.time(), "node": node_id, "field": key,
                            "from": prev.get(key), "to": st.get(key),
                        })
            self.last_state[node_id] = dict(st) if st else {}
        return ToolResult(ok=True, data=snap)

    def run(self, rounds: int = 1) -> dict[str, Any]:
        for _ in range(rounds):
            self.call_tool("poll")
            time.sleep(self.tick)
        return {"transitions": len(self.transitions), "snapshots": self.last_state}