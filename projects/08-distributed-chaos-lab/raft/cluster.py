"""Cluster lifecycle manager: spawns/stops real Raft node subprocesses."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))
from tracing import log_event  # noqa: E402

import logging

logger = logging.getLogger("ceit.raft.cluster")

# Allow a generous import time; each node is a fresh Python interpreter.
NODE_STARTUP_TIMEOUT = 15.0


class Cluster:
    def __init__(self, base_port: int = 9100, data_dir: Path | None = None) -> None:
        self.base_port = base_port
        self.repo_root = Path(__file__).resolve().parents[3]
        self.entry = self.repo_root / "projects" / "08-distributed-chaos-lab" / "raft_node.py"
        self.data_dir = data_dir or (self.repo_root / "data" / "projects" / "08-distributed-chaos-lab" / "nodes")
        self.processes: dict[str, subprocess.Popen] = {}
        self.ports: dict[str, int] = {}

    def _node_path(self, node_id: str) -> Path:
        return self.data_dir / node_id

    def start_node(self, node_id: str, peers: list[str]) -> None:
        if node_id in self.processes:
            return
        port = self.base_port + len(self.processes)
        self.ports[node_id] = port
        # A node is never its own peer (self-vote is implicit in the node logic).
        peer_entries = [
            f"{p}:127.0.0.1:{self.base_port + i}"
            for i, p in enumerate(peers) if p != node_id
        ]
        peer_arg = ",".join(peer_entries)
        node_dir = self._node_path(node_id)
        node_dir.mkdir(parents=True, exist_ok=True)
        self._node_logs: dict[str, object] = getattr(self, "_node_logs", {})
        logf = open(node_dir / "node.log", "a", encoding="utf-8")
        self._node_logs[node_id] = logf
        cmd = [
            sys.executable, str(self.entry),
            "--id", node_id, "--host", "127.0.0.1", "--port", str(port),
            "--peers", peer_arg, "--data", str(node_dir),
        ]
        proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, text=True)
        self.processes[node_id] = proc
        logger.info("started %s as PID %d on port %d", node_id, proc.pid, port)
        log_event(logger, "cluster.node_started", node=node_id, pid=proc.pid, port=port)

    def start(self, node_ids: list[str]) -> None:
        for node_id in node_ids:
            self.start_node(node_id, node_ids)

    def stop_node(self, node_id: str) -> None:
        proc = self.processes.get(node_id)
        if not proc:
            return
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        self.processes.pop(node_id, None)
        logger.info("stopped %s", node_id)
        log_event(logger, "cluster.node_stopped", node=node_id)

    def stop(self) -> None:
        for node_id in list(self.processes):
            self.stop_node(node_id)

    def address(self, node_id: str) -> tuple[str, int]:
        return ("127.0.0.1", self.ports[node_id])

    def is_alive(self, node_id: str) -> bool:
        proc = self.processes.get(node_id)
        return proc is not None and proc.poll() is None

    def query(self, node_id: str, message: dict, timeout: float = 2.0) -> dict | None:
        import socket  # local import to keep module import light
        import json
        addr = self.address(node_id)
        try:
            with socket.create_connection(addr, timeout=timeout) as sock:
                from raft.node import _json  # reuse framing
                sock.sendall(_json(message))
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

    def state(self, node_id: str) -> dict | None:
        reply = self.query(node_id, {"type": "state"})
        return reply if reply and reply.get("ok") else None

    def wait_for_leader(self, timeout: float = 10.0) -> str | None:
        """Wait until the same node is observed as leader on three consecutive
        polls — leadership must be stable (followers have heartbeats) before a
        client write is safe, otherwise the new leader can step down mid-write
        while followers' election deadlines fire."""
        deadline = time.monotonic() + timeout
        stable: str | None = None
        stable_since = 0.0
        while time.monotonic() < deadline:
            st = None
            for node_id in list(self.processes):
                s = self.state(node_id)
                if s and s.get("role") == "leader":
                    st = node_id
                    break
            if st == stable:
                if stable is None:
                    stable_since = time.monotonic()
                elif time.monotonic() - stable_since >= 0.3:
                    return stable
            else:
                stable = st
                stable_since = time.monotonic() if st else 0.0
            time.sleep(0.1)
        return stable

    def wait_for_commit_on(self, node_id: str, index: int, timeout: float = 5.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            st = self.state(node_id)
            if st and st.get("commit_index", 0) >= index:
                return True
            time.sleep(0.1)
        return False

    def all_state_machines(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for node_id in self.processes:
            st = self.state(node_id)
            out[node_id] = st.get("state_machine", {}) if st else {}
        return out