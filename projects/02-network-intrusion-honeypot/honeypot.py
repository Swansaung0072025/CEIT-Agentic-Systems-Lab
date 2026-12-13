"""Simulated honeypot: vulnerable-looking services that log every interaction.

Services are simulated listeners on localhost — no real vulnerabilities are exposed
or exploitable. Every connection and payload is recorded for forensic analysis.
"""
from __future__ import annotations

import socket
import threading
import time
from collections import defaultdict
from typing import Any


class HoneypotService:
    def __init__(self, name: str, port: int, banner: str = "service ready") -> None:
        self.name = name
        self.port = port
        self.banner = banner
        self.interactions: list[dict] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._server: socket.socket | None = None
        self.lock = threading.Lock()

    def start(self) -> None:
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(("127.0.0.1", self.port))
        self._server.listen(5)
        self._server.settimeout(0.5)
        self._stop.clear()
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()

    def _accept_loop(self) -> None:
        assert self._server is not None
        while not self._stop.is_set():
            try:
                conn, addr = self._server.accept()
            except (OSError, ValueError):
                continue
            threading.Thread(target=self._handle_conn, args=(conn, addr), daemon=True).start()

    def _handle_conn(self, conn: socket.socket, addr: tuple[str, int]) -> None:
        try:
            conn.settimeout(3.0)
            try:
                conn.sendall((self.banner + "\n").encode("utf-8"))
            except OSError:
                pass
            buf = b""
            while not self._stop.is_set():
                try:
                    chunk = conn.recv(4096)
                except OSError:
                    break
                if not chunk:
                    break
                buf += chunk
                if b"\n" in buf or len(buf) > 1024:
                    break
            payload = buf.decode("utf-8", errors="replace").strip()
            with self.lock:
                self.interactions.append(
                    {
                        "ts": time.time(),
                        "service": self.name,
                        "port": self.port,
                        "src_ip": addr[0],
                        "src_port": addr[1],
                        "payload": payload,
                    }
                )
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def stop(self) -> None:
        self._stop.set()
        try:
            if self._server:
                self._server.close()
        except OSError:
            pass

    def get_interactions(self) -> list[dict]:
        with self.lock:
            return list(self.interactions)


class Honeypot:
    def __init__(self) -> None:
        self.services: dict[str, HoneypotService] = {
            "ftp": HoneypotService("ftp", 19021, "FTP server ready"),
            "http": HoneypotService("http", 19080, "HTTP/1.1 200 OK"),
            "ssh": HoneypotService("ssh", 19022, "SSH-2.0-OpenSSH_7.4"),
        }

    def start(self) -> None:
        for svc in self.services.values():
            svc.start()

    def stop(self) -> None:
        for svc in self.services.values():
            svc.stop()

    def all_interactions(self) -> list[dict]:
        out: list[dict] = []
        for svc in self.services.values():
            out.extend(svc.get_interactions())
        return out

    def interactions_by_service(self) -> dict[str, list[dict]]:
        return {name: svc.get_interactions() for name, svc in self.services.items()}