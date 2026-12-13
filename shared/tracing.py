"""Structured JSON-lines logging to logs/lab.log plus stdout."""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

try:
    from .config import LabConfig
except ImportError:  # imported as top-level module with shared/ on sys.path
    from config import LabConfig


def setup_logging(config: LabConfig | None = None, name: str = "ceit") -> logging.Logger:
    config = config or LabConfig()
    config.logs_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, config.log_level.upper(), logging.INFO))
    logger.handlers.clear()

    fmt = logging.Formatter("%(message)s")

    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    fh = logging.FileHandler(config.logs_dir / "lab.log", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    logger.propagate = False
    return logger


def log_event(logger: logging.Logger, event: str, **fields) -> None:
    record = {"event": event, **fields}
    logger.info(json.dumps(record, ensure_ascii=False))