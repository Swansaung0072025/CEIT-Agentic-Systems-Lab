"""Simulated application service for Project 01.

Exposes /healthz and a Prometheus-style /metrics endpoint, plus injectable
faults (latency, error rate, crash) so the incident-response pipeline can be
driven against a real running process rather than fabricated numbers.

SIMULATED: the service and its faults are a local test double; no real
production system is touched.
"""
from __future__ import annotations

import json
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
ACCESS_LOG = LOG_DIR / "access.log"
APP_LOG = LOG_DIR / "app.log"

FAULT_TYPES = ("latency", "errors", "crash", "recover")


class ServiceState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.fault: str | None = None
        self.latency_ms: float = 0.0
        self.error_rate: float = 0.0
        self.crashed: bool = False
        self.requests = 0
        self.errors = 0
        self.total_latency_ms = 0.0

    def set_fault(self, fault: str | None, latency_ms: float = 0.0, error_rate: float = 0.0) -> None:
        with self.lock:
            self.fault = fault
            self.latency_ms = latency_ms
            self.error_rate = error_rate
            self.crashed = fault == "crash"

    def clear(self) -> None:
        self.set_fault(None)

    def snapshot(self) -> dict:
        with self.lock:
            # When a fault is active, the gauge reports the fault state itself
            # (the service is genuinely degraded). Otherwise it reports the
            # rolling average of observed requests.
            if self.fault == "latency":
                latency = self.latency_ms
            else:
                latency = self.total_latency_ms / self.requests if self.requests else 0.0
            if self.fault == "errors":
                error_rate = self.error_rate
            else:
                error_rate = self.errors / self.requests if self.requests else 0.0
            return {
                "fault": self.fault,
                "latency_ms": self.latency_ms,
                "error_rate": self.error_rate,
                "crashed": self.crashed,
                "requests": self.requests,
                "errors": self.errors,
                "avg_latency_ms": latency,
            }


STATE = ServiceState()


def _log(app: str, message: str) -> None:
    ts = time.strftime("%Y-%m-%dT%H:%M:%S")
    line = f"{ts} {app} {message}\n"
    (APP_LOG if app == "app" else ACCESS_LOG).open("a", encoding="utf-8").write(line)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # silence default stderr noise
        _log("access", f"{self.address_string()} - {fmt % args}")

    def _record_request(self, code: int, elapsed_ms: float) -> None:
        with STATE.lock:
            STATE.requests += 1
            if code >= 500:
                STATE.errors += 1
            STATE.total_latency_ms += elapsed_ms

    def _send(self, code: int, body: str = "", content_type: str = "text/plain") -> None:
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if STATE.crashed:
            self._send(503, "service unavailable\n")
            return
        if self.path == "/healthz":
            self._send(200, "ok\n")
            return
        if self.path == "/metrics":
            snap = STATE.snapshot()
            lines = [
                '# HELP service_up Whether the service is up',
                '# TYPE service_up gauge',
                f"service_up {0 if STATE.crashed else 1}",
                '# HELP service_request_latency_ms Request latency in milliseconds',
                '# TYPE service_request_latency_ms gauge',
                f"service_request_latency_ms {snap['avg_latency_ms']:.2f}",
                '# HELP service_error_rate Fraction of requests that errored',
                '# TYPE service_error_rate gauge',
                f"service_error_rate {snap['error_rate']:.4f}",
                '# HELP service_cpu_usage Estimated CPU usage fraction',
                '# TYPE service_cpu_usage gauge',
                f"service_cpu_usage {min(1.0, snap['avg_latency_ms'] / 500.0 + snap['error_rate']):.4f}",
                '# HELP service_memory_usage Estimated memory usage fraction',
                '# TYPE service_memory_usage gauge',
                f"service_memory_usage {min(1.0, 0.4 + snap['error_rate'] * 0.5):.4f}",
            ]
            self._send(200, "\n".join(lines) + "\n", "text/plain; version=0.0.4")
            return
        if self.path == "/fault/status":
            self._send(200, json.dumps(STATE.snapshot()) + "\n", "application/json")
            return
        self._send(404, "not found\n")

    def do_POST(self) -> None:
        if self.path.startswith("/fault/"):
            fault = self.path[len("/fault/"):]
            if fault not in FAULT_TYPES:
                self._send(400, "unknown fault\n")
                return
            STATE.set_fault(None if fault == "recover" else fault,
                            latency_ms=800.0 if fault == "latency" else 0.0,
                            error_rate=0.6 if fault == "errors" else 0.0)
            _log("app", f"fault injected: {fault}")
            self._send(200, json.dumps({"ok": True, "fault": fault}) + "\n", "application/json")
            return
        self._send(404, "not found\n")

    def do_PUT(self) -> None:
        # Simulate a deploy: POST /deploy with body {"version": "..."}
        if self.path == "/deploy":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8") if length else "{}"
            try:
                version = json.loads(body).get("version", "unknown")
            except json.JSONDecodeError:
                version = "unknown"
            _log("app", f"deploy version={version}")
            STATE.clear()
            self._send(200, json.dumps({"ok": True, "version": version}) + "\n", "application/json")
            return
        self._send(404, "not found\n")


def run(host: str = "127.0.0.1", port: int = 8701) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    _log("app", f"service started on {host}:{port}")
    return server