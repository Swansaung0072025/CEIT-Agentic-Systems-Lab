"""Agent runtime: structured tools, permission boundaries, retry limits, execution logs.

The deterministic engineering layer owns all real work (Raft consensus, telemetry
processing, packet analysis, query planning, ...). The AI reasoning layer is a
separate, optional model provider that only advises — it never invents telemetry,
benchmarks, security findings, or test results.
"""
from __future__ import annotations

import json
import logging
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class ToolResult:
    ok: bool
    data: Any = None
    error: str | None = None


class Tool(ABC):
    name: str = ""
    description: str = ""
    input_schema: dict = {}

    @abstractmethod
    def execute(self, **kwargs) -> ToolResult:
        raise NotImplementedError

    def validate_input(self, kwargs: dict) -> tuple[bool, str | None]:
        required = self.input_schema.get("required", [])
        for key in required:
            if key not in kwargs:
                return False, f"missing required field: {key}"
        return True, None


class FunctionTool(Tool):
    """Wraps a plain callable (returning dict or ToolResult) as a Tool."""

    def __init__(self, name: str, description: str, fn, input_schema: dict | None = None) -> None:
        self.name = name
        self.description = description
        self._fn = fn
        self.input_schema = input_schema or {}

    def execute(self, **kwargs) -> ToolResult:
        result = self._fn(**kwargs)
        if isinstance(result, ToolResult):
            return result
        return ToolResult(ok=True, data=result)


@dataclass
class ExecutionRecord:
    id: str
    agent: str
    action: str
    input: dict
    output: dict
    ok: bool
    timestamp: str


class ExecutionLog:
    """Append-only JSONL execution log. The source of truth for what ran and why."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, record: ExecutionRecord) -> None:
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record.__dict__, ensure_ascii=False) + "\n")

    def read(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]


class BaseAgent(ABC):
    def __init__(
        self,
        agent_id: str,
        name: str,
        log: ExecutionLog,
        approval_required: set[str] | None = None,
    ) -> None:
        self.agent_id = agent_id
        self.name = name
        self.log = log
        self.tools: dict[str, Tool] = {}
        self.approval_required = approval_required or set()
        self.retry_limit = 3

    def register(self, name_or_tool, tool=None) -> None:
        if tool is None:
            if isinstance(name_or_tool, Tool):
                self.tools[name_or_tool.name] = name_or_tool
            else:
                self.tools[name_or_tool.__name__] = FunctionTool(name_or_tool.__name__, "", name_or_tool)
        else:
            if isinstance(tool, Tool):
                self.tools[name_or_tool] = tool
            else:
                self.tools[name_or_tool] = FunctionTool(name_or_tool, "", tool)

    def call_tool(self, tool_name: str, **kwargs) -> ToolResult:
        record_id = str(uuid.uuid4())
        timestamp = datetime.now(timezone.utc).isoformat()

        if tool_name not in self.tools:
            result = ToolResult(ok=False, error=f"unknown tool: {tool_name}")
        else:
            tool = self.tools[tool_name]
            valid, err = tool.validate_input(kwargs)
            if not valid:
                result = ToolResult(ok=False, error=err)
            elif tool_name in self.approval_required:
                result = ToolResult(
                    ok=False,
                    error=f"human approval required for consequential action: {tool_name}",
                )
            else:
                last: ToolResult | None = None
                for _ in range(self.retry_limit):
                    try:
                        last = tool.execute(**kwargs)
                    except Exception as exc:  # log, never conceal
                        last = ToolResult(ok=False, error=f"{type(exc).__name__}: {exc}")
                    if last.ok:
                        break
                result = last or ToolResult(ok=False, error="no attempts made")

        self.log.append(
            ExecutionRecord(
                id=record_id,
                agent=self.agent_id,
                action=tool_name,
                input=kwargs,
                output={"ok": result.ok, "data": result.data, "error": result.error},
                ok=result.ok,
                timestamp=timestamp,
            )
        )
        logging.getLogger("ceit").info(
            json.dumps(
                {"event": "agent.tool_call", "agent": self.agent_id, "tool": tool_name, "ok": result.ok},
                ensure_ascii=False,
            )
        )
        return result

    @abstractmethod
    def run(self, *args, **kwargs):
        raise NotImplementedError