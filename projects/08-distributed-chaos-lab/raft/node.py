"""Raft consensus node implementation.

One process per node; peers communicate over real TCP (newline-delimited JSON).
Implements leader election, log replication, commit-on-majority, and crash
recovery from a persisted log + state file.

Implemented vs simulated: consensus logic is fully deterministic and real; the
machine is localhost TCP instead of a physical network. No claim of physical
cluster deployment is made.
"""
from __future__ import annotations

import json
import logging
import os
import random
import socket
import threading
import time
from pathlib import Path
from typing import Any

FOLLOWER = "follower"
CANDIDATE = "candidate"
LEADER = "leader"

HEARTBEAT_INTERVAL = 0.10          # seconds
ELECTION_TIMEOUT_MIN = 0.25        # seconds (wide enough to avoid repeated split-vote collisions)
ELECTION_TIMEOUT_MAX = 0.75        # seconds
RPC_TIMEOUT = 1.0
APPLY_PERSIST_EVERY = 1

logger = logging.getLogger("ceit.raft")


def _now() -> float:
    return time.monotonic()


def _json(obj: dict) -> bytes:
    return (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")


def _rpc(peer_addr: tuple[str, int], message: dict, timeout: float = RPC_TIMEOUT) -> dict | None:
    """Send one RPC to a peer, return parsed reply or None on failure."""
    try:
        with socket.create_connection(peer_addr, timeout=timeout) as sock:
            sock.sendall(_json(message))
            buf = b""
            sock.settimeout(timeout)
            while b"\n" not in buf:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                buf += chunk
            if not buf:
                return None
            return json.loads(buf.decode("utf-8").splitlines()[0])
    except OSError:
        return None


class NetworkInjector:
    """Per-peer simulated network faults (drop, delay, reorder).

    Labeled SIMULATED: applied inside the node's transport to mimic a faulty
    network without touching the host firewall or needing root/iptables.
    """

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.faults: dict[str, dict[str, Any]] = {}
        self._reorder_buffer: dict[str, list[tuple[CallableType | None, ...]]] = {}

    # --- configuration (received from the chaos agent) ---------------------
    def configure(self, peer_id: str, fault: dict[str, Any]) -> None:
        with self.lock:
            self.faults[peer_id] = dict(fault)

    def clear(self, peer_id: str) -> None:
        with self.lock:
            self.faults.pop(peer_id, None)
            self._reorder_buffer.pop(peer_id, None)

    # --- send path ---------------------------------------------------------
    def send(self, peer_id: str, payload: bytes, fn) -> None:
        """Optionally corrupt/delay/reorder, then call fn() to actually send."""
        with self.lock:
            fault = self.faults.get(peer_id)
        if not fault:
            fn(); return

        drop = float(fault.get("drop", 0.0))
        if random.random() < drop:
            return  # packet loss

        delay = float(fault.get("delay_ms", 0.0)) / 1000.0
        reorder = bool(fault.get("reorder", False))

        def emit() -> None:
            try:
                fn()
            except OSError:
                pass

        if delay > 0:
            timer = threading.Timer(delay, emit)
            timer.daemon = True
            timer.start()
            return

        if reorder:
            with self.lock:
                buf = self._reorder_buffer.setdefault(peer_id, [])
                if buf:
                    first_fn = buf.pop(0)
                    buf.append(emit)
                    # send the buffered one now, the new one next time
                    try:
                        first_fn()
                    except OSError:
                        pass
                    return
                buf.append(emit)
                return

        emit()


CallableType = Any


class RaftNode:
    def __init__(
        self,
        node_id: str,
        host: str,
        port: int,
        peers: dict[str, tuple[str, int]],
        data_dir: Path,
    ) -> None:
        self.node_id = node_id
        self.host = host
        self.port = port
        self.peers = peers  # {id: (host, port)}
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.data_dir / "state.json"
        self.log_path = self.data_dir / "log.jsonl"

        # --- volatile state ------------------------------------------------
        self.role = FOLLOWER
        self.current_term = 0
        self.voted_for: str | None = None
        self.log: list[dict] = []  # entries: {term, index, command}
        self.commit_index = 0
        self.last_applied = 0
        self.state_machine: dict[str, Any] = {}
        self.leader: str | None = None

        # --- leader volatile state ----------------------------------------
        self.next_index: dict[str, int] = {pid: 1 for pid in peers}
        self.match_index: dict[str, int] = {pid: 0 for pid in peers}

        # --- networking ----------------------------------------------------
        self.lock = threading.RLock()
        self.injector = NetworkInjector()
        self._server: socket.socket | None = None
        self._stop = threading.Event()

        # --- timing --------------------------------------------------------
        self._last_heartbeat = _now()
        self._election_deadline = _now() + random.uniform(ELECTION_TIMEOUT_MIN, ELECTION_TIMEOUT_MAX)

        self._load_persisted()
        logger.info("node %s started on %s:%d role=%s term=%d", node_id, host, port, self.role, self.current_term)

    # ------------------------------------------------------------------ persist
    def _load_persisted(self) -> None:
        if self.state_path.exists():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                self.current_term = int(data.get("term", 0))
                self.voted_for = data.get("voted_for")
                self.commit_index = int(data.get("commit_index", 0))
                self.last_applied = int(data.get("last_applied", 0))
                self.state_machine = data.get("state_machine", {})
            except (OSError, json.JSONDecodeError):
                logger.warning("failed to parse persisted state, starting clean")
        if self.log_path.exists():
            try:
                for line in self.log_path.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        self.log.append(json.loads(line))
            except (OSError, json.JSONDecodeError):
                logger.warning("failed to parse persisted log, starting clean")

    def _persist(self) -> None:
        state = {
            "term": self.current_term,
            "voted_for": self.voted_for,
            "commit_index": self.commit_index,
            "last_applied": self.last_applied,
            "state_machine": self.state_machine,
        }
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.state_path)

    def _append_log_entry(self, entry: dict) -> None:
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

    # ------------------------------------------------------------------ RPC handling
    def handle_message(self, message: dict) -> dict:
        mtype = message.get("type")
        with self.lock:
            if mtype == "RequestVote":
                return self._handle_request_vote(message)
            if mtype == "AppendEntries":
                return self._handle_append_entries(message)
            if mtype == "state":
                return {"ok": True, "role": self.role, "term": self.current_term,
                        "leader": self.leader, "commit_index": self.commit_index,
                        "state_machine": dict(self.state_machine), "log_len": len(self.log)}
            if mtype == "set":
                return self._handle_client_set(message)
            if mtype == "get":
                return {"ok": True, "value": self.state_machine.get(message.get("key"))}
            if mtype == "chaos.inject":
                return self._handle_chaos_inject(message)
            return {"ok": False, "error": f"unknown type: {mtype}"}

    def _handle_request_vote(self, m: dict) -> dict:
        term = int(m.get("term", 0))
        candidate = m.get("candidateId")
        last_index = int(m.get("lastLogIndex", 0))
        last_term = int(m.get("lastLogTerm", 0))

        if term < self.current_term:
            return {"term": self.current_term, "voteGranted": False}
        if term > self.current_term:
            self._step_down(term)
        our_last_term = self.log[-1]["term"] if self.log else 0
        up_to_date = (
            last_term > our_last_term
            or (last_term == our_last_term and last_index >= len(self.log))
        )
        if (self.voted_for is None or self.voted_for == candidate) and up_to_date:
            self.voted_for = candidate
            self._election_deadline = _now() + random.uniform(ELECTION_TIMEOUT_MIN, ELECTION_TIMEOUT_MAX)
            self._persist()
            logger.info("granted vote to %s in term %d", candidate, self.current_term)
            return {"term": self.current_term, "voteGranted": True}
        return {"term": self.current_term, "voteGranted": False}

    def _handle_append_entries(self, m: dict) -> dict:
        term = int(m.get("term", 0))
        leader = m.get("leaderId")
        prev_index = int(m.get("prevLogIndex", 0))
        prev_term = int(m.get("prevLogTerm", 0))
        entries = m.get("entries", [])
        leader_commit = int(m.get("leaderCommit", 0))

        if term < self.current_term:
            return {"term": self.current_term, "success": False}
        if term > self.current_term:
            self._step_down(term)
        self.role = FOLLOWER
        self.leader = leader
        self._election_deadline = _now() + random.uniform(ELECTION_TIMEOUT_MIN, ELECTION_TIMEOUT_MAX)

        if prev_index > 0:
            if prev_index > len(self.log) or self.log[prev_index - 1]["term"] != prev_term:
                logger.info("node %s rejects AppendEntries from %s: prevIndex=%d prevTerm=%d log_len=%d", self.node_id, m.get("leaderId"), prev_index, prev_term, len(self.log))
                return {"term": self.current_term, "success": False}

        # Append new entries, dropping conflicting ones.
        insertion = prev_index
        for entry in entries:
            idx = int(entry.get("index", 0))
            if idx <= insertion:
                continue
            if idx <= len(self.log) and self.log[idx - 1]["term"] != entry["term"]:
                self.log = self.log[: idx - 1]
                self._rewrite_log()
            if idx > len(self.log) + 0:
                pass
            if idx == len(self.log) + 1:
                self.log.append(entry)
                self._append_log_entry(entry)
            elif idx <= len(self.log):
                self.log[idx - 1] = entry
        self._persist()

        if leader_commit > self.commit_index:
            self.commit_index = min(leader_commit, len(self.log))
            self._apply_committed()

        return {"term": self.current_term, "success": True, "matchIndex": len(self.log)}

    def _handle_client_set(self, m: dict) -> dict:
        if self.role != LEADER:
            return {"ok": False, "error": "not leader", "leader": self.leader}
        key = m.get("key")
        value = m.get("value")
        index = len(self.log) + 1
        entry = {"term": self.current_term, "index": index, "command": ["set", key, value]}
        self.log.append(entry)
        self._append_log_entry(entry)
        self._persist()

        # Replicate to followers, wait for majority ack.
        acks = 1  # self
        lock = threading.Lock()
        results = {"ok": False}

        def ask(peer_id: str, addr: tuple[str, int]) -> None:
            nonlocal acks
            next_idx = self.next_index.get(peer_id, 1)
            prev_index = next_idx - 1
            prev_term = self.log[prev_index - 1]["term"] if prev_index > 0 else 0
            send_entries = self.log[prev_index:]
            reply_container: list = [None]

            def probe() -> None:
                nonlocal acks
                reply_container[0] = _rpc(addr, {"type": "AppendEntries", "term": self.current_term,
                                                 "leaderId": self.node_id, "prevLogIndex": prev_index,
                                                 "prevLogTerm": prev_term, "entries": send_entries,
                                                 "leaderCommit": self.commit_index})
                reply = reply_container[0]
                if reply is not None and int(reply.get("term", 0)) > self.current_term:
                    # Higher term anywhere in the cluster: step down immediately.
                    with self.lock:
                        self._step_down(int(reply["term"]))
                    return
                reply = reply_container[0]
                if reply is None:
                    return  # peer unreachable under injected faults
                if int(reply.get("term", 0)) > self.current_term:
                    return  # stepped down to follower
                if reply.get("success"):
                    with lock:
                        self.next_index[peer_id] = len(self.log) + 1
                        self.match_index[peer_id] = len(self.log)
                        acks += 1
                        if acks > len(self.peers) // 2 and not results["ok"]:
                            results["ok"] = True
                            # Clamp to the log length: a concurrent rollback may
                            # have popped entries this ack was never meant for.
                            self.commit_index = min(self.commit_index + 1, len(self.log))
                            self._apply_committed()
                            self._persist()

            # Simulated link faults (drop/delay/reorder) apply here.
            self.injector.send(peer_id, b"", probe)

        threads = []
        for pid, addr in self.peers.items():
            t = threading.Thread(target=ask, args=(pid, addr), daemon=True)
            threads.append(t); t.start()
        for t in threads:
            t.join(timeout=RPC_TIMEOUT)

        if results["ok"]:
            logger.info("committed set %s=%s at index %d", key, value, index)
            return {"ok": True, "committed": index, "term": self.current_term}
        # Roll back the uncommitted entry to keep log consistent.
        self.log.pop()
        self._rewrite_log()
        self._persist()
        return {"ok": False, "error": "replication timeout", "leader": self.leader}

    def _handle_chaos_inject(self, m: dict) -> dict:
        peer = m.get("peer")
        if not peer:
            return {"ok": False, "error": "missing peer"}
        self.injector.configure(peer, {k: v for k, v in m.items()
                                       if k in ("drop", "delay_ms", "reorder", "clock_drift_ms")})
        logger.info("chaos inject on %s: %s", peer, m)
        return {"ok": True}

    # ------------------------------------------------------------------ helpers
    def _step_down(self, term: int) -> None:
        self.current_term = term
        self.role = FOLLOWER
        self.voted_for = None
        self.leader = None
        self._persist()
        logger.info("node %s stepped down follower <- term %d", self.node_id, term)

    def _apply_committed(self) -> None:
        while self.last_applied < self.commit_index:
            entry = self.log[self.last_applied]
            self.last_applied += 1
            command = entry.get("command", [])
            if command and command[0] == "set":
                _, key, value = command
                self.state_machine[key] = value
        self._persist()

    def _rewrite_log(self) -> None:
        tmp = self.log_path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as handle:
            for entry in self.log:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        os.replace(tmp, self.log_path)

    # ------------------------------------------------------------------ roles
    def _become_candidate(self) -> None:
        self.current_term += 1
        self.role = CANDIDATE
        self.voted_for = self.node_id
        self.leader = None
        self._election_deadline = _now() + random.uniform(ELECTION_TIMEOUT_MIN, ELECTION_TIMEOUT_MAX)
        self._persist()
        logger.info("node %s became candidate term %d", self.node_id, self.current_term)
        threading.Thread(target=self._request_votes, daemon=True).start()

    def _request_votes(self) -> None:
        my_last_term = self.log[-1]["term"] if self.log else 0
        votes = 1  # self
        lock = threading.Lock()

        def ask(peer_id: str, addr: tuple[str, int]) -> None:
            nonlocal votes
            reply = _rpc(addr, {"type": "RequestVote", "term": self.current_term,
                                "candidateId": self.node_id,
                                "lastLogIndex": len(self.log), "lastLogTerm": my_last_term})
            if reply and reply.get("voteGranted"):
                with lock:
                    votes += 1

        threads = []
        for pid, addr in self.peers.items():
            t = threading.Thread(target=ask, args=(pid, addr), daemon=True)
            threads.append(t); t.start()
        for t in threads:
            t.join(timeout=RPC_TIMEOUT)

        with self.lock:
            won = self.role == CANDIDATE and votes > len(self.peers) // 2
            if not won and self.role == CANDIDATE:
                # Inconclusive election: revert to follower and retry after a
                # fresh randomized timeout (avoids perpetual term collisions
                # when two candidates vote for themselves in the same term).
                self.role = FOLLOWER
                self.leader = None
                self._election_deadline = _now() + random.uniform(ELECTION_TIMEOUT_MIN, ELECTION_TIMEOUT_MAX)
        if won:
            self._become_leader()

    def _become_leader(self) -> None:
        with self.lock:
            self.role = LEADER
            self.leader = self.node_id
            self.next_index = {pid: len(self.log) + 1 for pid in self.peers}
            self.match_index = {pid: 0 for pid in self.peers}
            self.match_index[self.node_id] = len(self.log)
        self._last_heartbeat = _now()
        logger.info("node %s became leader term %d", self.node_id, self.current_term)
        self._persist()

    # ------------------------------------------------------------------ main loop
    def run_forever(self) -> None:
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind((self.host, self.port))
        self._server.listen(8)
        self._server.settimeout(0.5)
        accept_thread = threading.Thread(target=self._accept_loop, daemon=True)
        accept_thread.start()
        try:
            while not self._stop.is_set():
                now = _now()
                if self.role == LEADER and now - self._last_heartbeat >= HEARTBEAT_INTERVAL:
                    self._send_heartbeats()
                    self._last_heartbeat = now
                elif self.role == FOLLOWER and now >= self._election_deadline:
                    self._become_candidate()
                time.sleep(0.04)
        finally:
            self.stop()

    def _accept_loop(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._server.accept()  # type: ignore[union-attr]
            except (OSError, ValueError):
                continue
            threading.Thread(target=self._handle_conn, args=(conn,), daemon=True).start()

    def _handle_conn(self, conn: socket.socket) -> None:
        try:
            conn.settimeout(RPC_TIMEOUT)
            buf = b""
            while not self._stop.is_set():
                try:
                    chunk = conn.recv(4096)
                except OSError:
                    break
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if not line.strip():
                        continue
                    try:
                        message = json.loads(line.decode("utf-8"))
                    except json.JSONDecodeError:
                        continue
                    reply = self.handle_message(message)
                    conn.sendall(_json(reply))
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def _send_heartbeats(self) -> None:
        for pid, addr in self.peers.items():
            next_idx = self.next_index.get(pid, 1)
            prev_index = min(next_idx - 1, len(self.log))
            prev_term = self.log[prev_index - 1]["term"] if prev_index > 0 else 0
            entries = self.log[prev_index:]

            def probe(address=addr, term=self.current_term) -> None:
                reply = _rpc(address, {"type": "AppendEntries", "term": term,
                                       "leaderId": self.node_id, "prevLogIndex": prev_index,
                                       "prevLogTerm": prev_term, "entries": entries,
                                       "leaderCommit": self.commit_index})
                if reply is not None and int(reply.get("term", 0)) > term:
                    with self.lock:
                        self._step_down(int(reply["term"]))
                    return
                if not reply.get("success"):
                    # Log mismatch: back off next_index so the next round resends
                    # from an earlier entry, exactly as Raft requires after an
                    # AppendEntries rejection.
                    with self.lock:
                        self.next_index[pid] = max(1, self.next_index.get(pid, 1) - 1)
                    return

            # Simulated link faults (drop/delay/reorder) apply here; a dropped
            # heartbeat is simply missed — the next round retries. pid is bound
            # per iteration so each peer gets its own heartbeat thread.
            threading.Thread(
                target=lambda pid=pid: self.injector.send(pid, b"", probe), daemon=True
            ).start()

        # Advance commit index on majority match (leader-only bookkeeping).
        with self.lock:
            if self.role != LEADER:
                return
            for n in range(self.commit_index + 1, len(self.log) + 1):
                if self.log[n - 1]["term"] != self.current_term:
                    continue
                replicas = sum(1 for pid, mi in self.match_index.items() if mi >= n) + 1
                if replicas > len(self.peers) // 2:
                    self.commit_index = n
                else:
                    break
            if self.commit_index > self.last_applied:
                self._apply_committed()

    def stop(self) -> None:
        self._stop.set()
        try:
            if self._server:
                self._server.close()
        except OSError:
            pass