"""Configuration management for the CEIT lab.

Reads from environment variables and optional .env files. Existing environment
variables always win. Never hardcodes credentials; never prints them.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def load_env() -> None:
    _load_env_file(REPO_ROOT / ".env")
    _load_env_file(REPO_ROOT / ".env.local")


@dataclass
class LabConfig:
    repo_root: Path = REPO_ROOT
    model_provider: str = field(default_factory=lambda: os.getenv("CEIT_MODEL_PROVIDER", "fallback"))
    ollama_host: str = field(default_factory=lambda: os.getenv("OLLAMA_HOST", "http://localhost:11434"))
    ollama_model: str = field(default_factory=lambda: os.getenv("CEIT_MODEL", "phi3:mini"))
    openrouter_api_key: str | None = field(default_factory=lambda: os.getenv("OPENROUTER_API_KEY"))
    log_level: str = field(default_factory=lambda: os.getenv("CEIT_LOG_LEVEL", "INFO"))
    demo_mode: bool = field(default_factory=lambda: os.getenv("CEIT_DEMO_MODE", "1") == "1")

    def __post_init__(self) -> None:
        self.data_dir = self.repo_root / "data"
        self.logs_dir = self.repo_root / "logs"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)