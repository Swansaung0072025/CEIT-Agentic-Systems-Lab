"""Telemetry sink: append-only JSONL measurements. Every entry carries a source
label so simulated vs measured data is always distinguishable."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class Telemetry:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, source: str, metric: str, value, unit: str = "", simulated: bool = False, **extra) -> None:
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "source": source,
            "metric": metric,
            "value": value,
            "unit": unit,
            "simulated": bool(simulated),
        }
        record.update(extra)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def read(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [
            json.loads(line)
            for line in self.path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]