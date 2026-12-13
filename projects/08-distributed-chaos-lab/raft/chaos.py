"""Chaos Engineering Agent for Project 08.

Injects faults into a running Raft cluster: node crashes, leader failure,
network partition / packet loss / latency / reordering, and recovery. Every
action is logged through the agent runtime; faults are simulated at the node
transport layer (localhost TCP), never touching the host network stack.
"""
from __future__ import annotations

import json
import socket
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))
from agent_runtime import BaseAgent, ToolResult  # noqa: E402
from raft.cluster import Cluster  # noqa: E402


class ChaosEngineeringAgent(BaseAgent):
    def __init__(self, cluster: Cluster, log, approval_required: set[str] | None = None):
        super().__init__("chaos-agent", "ChaosEngineeringAgent", log, approval_required)
        self.cluster = cluster
        self.register("crash_node", self._tool_crash_node)
        self.register("recover_node", self._tool_recover_node)
        self.register("partition", self._tool_partition)
        self.register("heal", self._tool_heal)
        self.register("inject_link", self._tool_inject_link)
        self.history: list[dict] = []

    # ---------------------------------------------------------------- RPC helper
    def _node_rpc(self, node_id: str, message: dict, timeout: float = 2.0) -> dict | None:
        proc = self.cluster.processes.get(node_id)
        if not proc or proc.poll() is not None:
            return None
        import raft.node as rn  # noqa: WPS433
        addr = ("127.0.0.1", self.cluster.ports[node_id])
        try:
            with socket.create_connection(addr, timeout=timeout) as sock:
                sock.sendall(rn._json(message))  # type: ignore[attr-defined]
                buf = b""
                sock.settimeout(timeout)
                while b"\n" not in buf:
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    buf += chunk
                return json.loads(buf.decode("utf-8").splitlines()[0]) if buf else None
        except OSError:
            return None

    # ---------------------------------------------------------------- tools
    def _tool_crash_node(self, node_id: str) -> ToolResult:
        self.cluster.stop_node(node_id)
        self.history.append({"ts": time.time(), "action": "crash", "node": node_id})
        return ToolResult(ok=True, data={"node": node_id, "action": "crash",
                                         "alive": self.cluster.is_alive(node_id)})

    def _tool_recover_node(self, node_id: str, peers: list[str]) -> ToolResult:
        self.cluster.start_node(node_id, peers)
        self.history.append({"ts": time.time(), "action": "recover", "node": node_id})
        return ToolResult(ok=True, data={"node": node_id, "action": "recover",
                                         "alive": self.cluster.is_alive(node_id)})

    def _tool_partition(self, node_a: str, node_b: str) -> ToolResult:
        for src, dst in ((node_a, node_b), (node_b, node_a)):
            self._node_rpc(src, {"type": "chaos.inject", "peer": dst, "drop": 1.0})
        self.history.append({"ts": time.time(), "action": "partition", "pair": [node_a, node_b]})
        return ToolResult(ok=True, data={"pair": [node_a, node_b], "action": "partition"})

    def _tool_heal(self, node_a: str, node_b: str) -> ToolResult:
        for src, dst in ((node_a, node_b), (node_b, node_a)):
            self._node_rpc(src, {"type": "chaos.inject", "peer": dst, "drop": 0.0,
                                 "delay_ms": 0, "reorder": False})
        self.history.append({"ts": time.time(), "action": "heal", "pair": [node_a, node_b]})
        return ToolResult(ok=True, data={"pair": [node_a, node_b], "action": "heal"})

    def _tool_inject_link(self, node_id: str, peer_id: str, drop: float = 0.0,
                          delay_ms: float = 0.0, reorder: bool = False) -> ToolResult:
        reply = self._node_rpc(node_id, {"type": "chaos.inject", "peer": peer_id,
                                         "drop": drop, "delay_ms": delay_ms, "reorder": reorder})
        ok = bool(reply and reply.get("ok"))
        self.history.append({"ts": time.time(), "action": "inject_link", "node": node_id,
                             "peer": peer_id, "drop": drop, "delay_ms": delay_ms, "reorder": reorder})
        return ToolResult(ok=ok, data={"node": node_id, "peer": peer_id, "drop": drop,
                                       "delay_ms": delay_ms, "reorder": reorder})

    def run(self, scenario: str = "none") -> dict[str, Any]:
        return {"scenario": scenario, "actions": self.history}