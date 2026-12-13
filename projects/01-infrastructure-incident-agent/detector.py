"""Threshold-based anomaly detection over Prometheus samples."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def detect_anomalies(sink,
                     latency_threshold_ms: float = 500.0,
                     error_rate_threshold: float = 0.10) -> list[dict[str, Any]]:
    """Return anomaly events from samples (never fabricate).

    ``sink`` may be a path to a JSONL telemetry file or an iterable of sample
    dicts (handy for tests that already have samples in memory).
    """
    if isinstance(sink, (str, Path)):
        path = Path(sink)
        if not path.exists():
            return []
        raw = path.read_text(encoding="utf-8").splitlines()
    else:
        raw = None
        samples = list(sink)

    events: list[dict[str, Any]] = []
    sample_iter = samples if raw is None else (
        json.loads(line) for line in raw if line.strip()
    )
    for s in sample_iter:
        if not s.get("up"):
            events.append({
                "ts": s.get("ts"), "type": "service_down",
                "severity": "critical", "detail": "service_up == 0",
                "source": "prometheus",
            })
            continue
        latency = s.get("latency_ms")
        error_rate = s.get("error_rate")
        if latency is not None and latency >= latency_threshold_ms:
            events.append({
                "ts": s.get("ts"), "type": "high_latency",
                "severity": "warning",
                "detail": f"latency {latency:.1f}ms >= {latency_threshold_ms}ms",
                "source": "prometheus",
            })
        if error_rate is not None and error_rate >= error_rate_threshold:
            events.append({
                "ts": s.get("ts"), "type": "high_error_rate",
                "severity": "critical",
                "detail": f"error_rate {error_rate:.2f} >= {error_rate_threshold}",
                "source": "prometheus",
            })
    return events