"""Prometheus-style metrics scraper.

Scrapes the service /metrics endpoint on an interval and appends samples to a
JSONL telemetry file. Every sample carries source="prometheus" so scraped data
is never confused with agent-inferred values.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path


class MetricsCollector:
    def __init__(self, metrics_url: str, sink: Path, interval: float = 0.5) -> None:
        self.metrics_url = metrics_url
        self.sink = sink
        self.interval = interval
        self.sink.parent.mkdir(parents=True, exist_ok=True)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # threading imported at module top
    def start(self) -> None:
        import threading

        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self.scrape_once()
            self._stop.wait(self.interval)

    def stop(self, timeout: float = 3.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=timeout)

    def scrape_once(self) -> dict | None:
        try:
            with urllib.request.urlopen(self.metrics_url, timeout=3.0) as resp:
                text = resp.read().decode("utf-8")
        except (urllib.error.URLError, OSError):
            sample = {"source": "prometheus", "up": False, "ts": time.time()}
        else:
            values: dict[str, float] = {}
            for line in text.splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split()
                if len(parts) == 2:
                    try:
                        values[parts[0]] = float(parts[1])
                    except ValueError:
                        continue
            up = values.get("service_up", 0) == 1
            sample = {
                "source": "prometheus",
                "ts": time.time(),
                "up": up,
                "latency_ms": values.get("service_request_latency_ms"),
                "error_rate": values.get("service_error_rate"),
                "cpu_usage": values.get("service_cpu_usage"),
                "memory_usage": values.get("service_memory_usage"),
            }
        with self.sink.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(sample) + "\n")
        return sample



def collect_for(seconds: float, metrics_url: str, sink: Path) -> list[dict]:
    """Blocking helper: scrape every 0.5s for `seconds`, return samples."""
    collector = MetricsCollector(metrics_url, sink, interval=0.5)
    collector.start()
    time.sleep(seconds)
    collector.stop()
    return [
        json.loads(line)
        for line in sink.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]