"""Network Coordination Agent — sampling-rate adjustment, mesh reroute."""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from agent_runtime import BaseAgent, ToolResult  # noqa: E402


class NetworkCoordinationAgent(BaseAgent):
    def __init__(self, nodes, log):
        super().__init__("network-coordinator", "NetworkCoordinationAgent", log)
        self.nodes = nodes  # {node_id: SensorNode}
        self.register("adjust_sampling", self._tool_adjust_sampling)
        self.register("reroute", self._tool_reroute)

    def _tool_adjust_sampling(self, node_id: str, value_ms: float) -> ToolResult:
        node = self.nodes.get(node_id)
        if not node:
            return ToolResult(ok=False, error=f"unknown node: {node_id}")
        res = node.apply_command({"action": "set_sample_rate", "value_ms": value_ms})
        return ToolResult(ok=True, data=res)

    def _tool_reroute(self, node_id: str, via: str) -> ToolResult:
        node = self.nodes.get(node_id)
        if not node:
            return ToolResult(ok=False, error=f"unknown node: {node_id}")
        res = node.apply_command({"action": "reroute", "via": via})
        return ToolResult(ok=True, data=res)

    def run(self, actions: list[dict]) -> dict[str, Any]:
        results: dict[str, Any] = {}
        for action in actions:
            kind = action.get("kind")
            nid = action.get("node")
            if kind == "adjust_sampling":
                results[action.get("id", nid)] = self.call_tool(
                    "adjust_sampling", node_id=nid, value_ms=float(action.get("value_ms", 200.0))
                ).data or {}
            elif kind == "reroute":
                results[action.get("id", nid)] = self.call_tool(
                    "reroute", node_id=nid, via=action.get("via", "backup")
                ).data or {}
        return results