"""Root-Cause Analysis Agent for Project 08.

Scans the execution / transition history and forms evidence-backed hypotheses
about what happened during chaos scenarios (e.g. a leader crashing before
replication completed, a minority partition being unable to commit).
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))
from agent_runtime import BaseAgent, ToolResult  # noqa: E402


class RootCauseAnalysisAgent(BaseAgent):
    def __init__(self, monitor_transitions: list[dict], chaos_history: list[dict], log):
        super().__init__("rc-agent", "RootCauseAnalysisAgent", log)
        self.transitions = monitor_transitions
        self.chaos = chaos_history
        self.last_report: dict[str, Any] = {}
        self.register("rc.report", self._tool_report)

    def _tool_report(self, report: dict) -> dict:
        self.last_report = report
        return report

    def analyze(self) -> dict[str, Any]:
        hypotheses: list[dict] = []
        crashes = [c for c in self.chaos if c.get("action") == "crash"]
        partitions = [p for p in self.chaos if p.get("action") == "partition"]
        heals = [h for h in self.chaos if h.get("action") == "heal"]

        leader_crashes = [t for t in self.transitions if t.get("field") == "role" and t.get("to") == "leader"]
        if crashes and leader_crashes:
            hypotheses.append({
                "hypothesis": "leader crash triggered re-election",
                "evidence": [f"crash of {c['node']}" for c in crashes],
                "supporting_transitions": leader_crashes[-3:],
                "verdict": "expected Raft behavior — new leader elected by majority",
            })

        if partitions:
            hypotheses.append({
                "hypothesis": "minority partition cannot commit",
                "evidence": [f"partition {p['pair']}" for p in partitions],
                "verdict": "expected — writes only succeed on the majority side",
            })

        if heals and partitions:
            hypotheses.append({
                "hypothesis": "post-heal convergence via AppendEntries backfill",
                "evidence": [f"heal {h['pair']}" for h in heals],
                "verdict": "expected — rejoining node catches up from leader's log",
            })

        if not hypotheses:
            hypotheses.append({
                "hypothesis": "no faults injected",
                "verdict": "cluster operated under normal conditions",
            })

        report = {"hypotheses": hypotheses, "events": len(self.transitions)}
        self.call_tool("rc.report", report=report)
        return report

    def run(self) -> dict[str, Any]:
        return self.analyze()