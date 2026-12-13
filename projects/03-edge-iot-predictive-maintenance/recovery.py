"""Recovery Agent — issues control commands, records acknowledgements, documents state."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from agent_runtime import BaseAgent, ToolResult  # noqa: E402


class RecoveryAgent(BaseAgent):
    def __init__(self, nodes, monitor, coordinator, log, data_dir: Path):
        super().__init__("recovery", "RecoveryAgent", log)
        self.nodes = nodes
        self.monitor = monitor
        self.coordinator = coordinator
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.actions_log = self.data_dir / "control_actions.jsonl"
        self.register("issue_command", self._tool_issue_command)

    def _tool_issue_command(self, node_id: str, action: str, value=None, via: str = "backup") -> ToolResult:
        node = self.nodes.get(node_id)
        if not node:
            return ToolResult(ok=False, error=f"unknown node: {node_id}")

        record = {
            "ts": time.time(),
            "node": node_id,
            "action": action,
            "value": value,
            "via": via,
            "ack": None,
        }

        if action == "set_sample_rate":
            res = self.coordinator.call_tool("adjust_sampling", node_id=node_id, value_ms=float(value))
        elif action == "reroute":
            res = self.coordinator.call_tool("reroute", node_id=node_id, via=via)
        elif action == "reset_faults":
            res = node.apply_command({"action": "reset_faults"})
            res = {"ok": True, "data": res}
        else:
            return ToolResult(ok=False, error=f"unknown action: {action}")

        record["ack"] = res.data if res.ok else res.error
        record["success"] = bool(res.ok)

        with self.actions_log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")

        return ToolResult(ok=res.ok, data={
            "node": node_id,
            "action": action,
            "acknowledged": bool(res.ok),
            "detail": record["ack"],
        })

    def document_state(self) -> dict[str, Any]:
        state: dict[str, Any] = {}
        for nid, node in self.nodes.items():
            latest = self.monitor.latest(nid)
            state[nid] = {
                "latest_telemetry": latest,
                "sample_interval_ms": node.sample_interval_ms,
                "routed_via": node.routed_via,
                "ack_count": len(node.acks),
            }
        path = self.data_dir / "final_state.json"
        path.write_text(json.dumps(state, indent=2), encoding="utf-8")
        return {"state_file": str(path), "nodes": state}

    def run(self, commands: list[dict]) -> dict[str, Any]:
        results: dict[str, Any] = {}
        for cmd in commands:
            res = self.call_tool(
                "issue_command",
                node_id=cmd.get("node"),
                action=cmd.get("action"),
                value=cmd.get("value"),
                via=cmd.get("via", "backup"),
            )
            results[cmd.get("id", cmd.get("node"))] = res.data or {}
        final = self.document_state()
        results["final_state"] = final
        return results