"""Model provider abstraction: Ollama (local) primary, environment-configured,
fallback when no model service is available.

Credentials come from environment variables only — never hardcoded, printed, or
committed. Deterministic core functionality never requires an LLM API.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class ModelResponse:
    text: str
    provider: str
    model: str
    error: str | None = None


class ModelProvider(ABC):
    @abstractmethod
    def generate(self, prompt: str, system: str | None = None, **kwargs) -> ModelResponse:
        raise NotImplementedError

    @abstractmethod
    def available(self) -> bool:
        raise NotImplementedError


class OllamaProvider(ModelProvider):
    """Local Ollama provider. No API key required; host/url from env only."""

    def __init__(self, host: str, model: str, timeout: float = 30.0) -> None:
        self.host = host.rstrip("/")
        self.model = model
        self.timeout = timeout

    def available(self) -> bool:
        try:
            req = urllib.request.Request(f"{self.host}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status == 200
        except Exception:
            return False

    def generate(self, prompt: str, system: str | None = None, **kwargs) -> ModelResponse:
        payload = {"model": self.model, "prompt": prompt, "stream": False}
        if system:
            payload["system"] = system
        payload.update(kwargs)
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.host}/api/generate",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            return ModelResponse(
                text=body.get("response", ""), provider="ollama", model=self.model
            )
        except Exception as exc:  # never conceal provider failure
            return ModelResponse(
                text="", provider="ollama", model=self.model, error=str(exc)
            )


class FallbackProvider(ModelProvider):
    """Deterministic fallback when no model service is reachable. Clearly marked;
    never fabricates measurements or findings."""

    def __init__(self, reason: str = "model unavailable") -> None:
        self.reason = reason

    def available(self) -> bool:
        return True

    def generate(self, prompt: str, system: str | None = None, **kwargs) -> ModelResponse:
        return ModelResponse(
            text=(
                f"[FALLBACK MODEL — {self.reason}] "
                "Deterministic engineering path used; no LLM inference performed."
            ),
            provider="fallback",
            model="fallback",
        )


def build_provider(provider_name: str | None = None) -> ModelProvider:
    name = provider_name or os.getenv("CEIT_MODEL_PROVIDER", "fallback")
    if name == "ollama":
        host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        model = os.getenv("CEIT_MODEL", "phi3:mini")
        provider = OllamaProvider(host=host, model=model)
        if not provider.available():
            return FallbackProvider(reason=f"ollama unreachable at {host}")
        return provider
    if name == "openrouter":
        if not os.getenv("OPENROUTER_API_KEY"):
            return FallbackProvider(reason="openrouter key missing")
        return FallbackProvider(reason="openrouter provider not wired (use fallback)")
    return FallbackProvider(reason=f"unknown provider: {name}")