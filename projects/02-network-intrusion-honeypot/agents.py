"""Agents for Project 02 — Packet Analysis, Threat Classification, Deception,
Threat Intelligence, Defensive Rule Generation.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.agent_runtime import BaseAgent, ToolResult  # noqa: E402


class PacketAnalysisAgent(BaseAgent):
    """Parses packets and runs the intrusion detection engine."""

    def __init__(self, log):
        super().__init__("packet-analysis", "PacketAnalysisAgent", log)
        self.register("analyze", self._tool_analyze)

    def _tool_analyze(self, packets: list[dict]) -> dict:
        # Local import to avoid forcing the ids_engine import at module load.
        from ids_engine import analyze  # noqa: E402

        return analyze(packets)

    def run(self, packets: list[dict]) -> dict[str, Any]:
        res = self.call_tool("analyze", packets=packets)
        return res.data or {}


class ThreatClassificationAgent(BaseAgent):
    """Classifies each detection event by severity and confidence."""

    def __init__(self, log):
        super().__init__("threat-classification", "ThreatClassificationAgent", log)
        self.register("classify", self._tool_classify)

    def _tool_classify(self, events: list[dict]) -> dict:
        classified: list[dict] = []
        for ev in events:
            sev = ev.get("severity", "unknown")
            confidence = "high" if sev in ("critical", "high") else "medium"
            classified.append(
                {
                    **ev,
                    "classification": sev,
                    "confidence": confidence,
                    "classified_at": __import__("time").time(),
                }
            )
        return {
            "events": classified,
            "counts": {
                "critical": sum(1 for e in classified if e.get("severity") == "critical"),
                "high": sum(1 for e in classified if e.get("severity") == "high"),
                "medium": sum(1 for e in classified if e.get("severity") == "medium"),
                "low": sum(1 for e in classified if e.get("severity") == "low"),
            },
        }

    def run(self, events: list[dict]) -> dict[str, Any]:
        res = self.call_tool("classify", events=events)
        return res.data or {}


class DeceptionAgent(BaseAgent):
    """Controls the honeypot and records attacker interactions."""

    def __init__(self, honeypot, log):
        super().__init__("deception", "DeceptionAgent", log)
        self.honeypot = honeypot
        self.register("start_honeypot", self._tool_start)
        self.register("collect_interactions", self._tool_collect)

    def _tool_start(self) -> dict:
        self.honeypot.start()
        return {"started": True, "services": list(self.honeypot.services.keys())}

    def _tool_collect(self) -> dict:
        interactions = self.honeypot.all_interactions()
        return {
            "interaction_count": len(interactions),
            "interactions": interactions,
            "by_service": self.honeypot.interactions_by_service(),
        }

    def run(self, collect: bool = True) -> dict[str, Any]:
        self.call_tool("start_honeypot")
        if collect:
            return self.call_tool("collect_interactions").data or {}
        return {"started": True}


class ThreatIntelligenceAgent(BaseAgent):
    """Maps detected events to MITRE ATT&CK techniques where evidence supports it."""

    def __init__(self, log):
        super().__init__("threat-intelligence", "ThreatIntelligenceAgent", log)
        self.register("map_attacks", self._tool_map)

    # Technique descriptions from the MITRE ATT&CK framework (public knowledge).
    TECHNIQUES = {
        "T1046": "Network Service Scanning",
        "T1190": "Exploit Public-Facing Application",
        "T1219": "Remote Access Software",
        "T1499": "Endpoint Denial of Service",
    }

    def _tool_map(self, events: list[dict]) -> dict:
        mapped: list[dict] = []
        for ev in events:
            mapped.append(
                {
                    "event_type": ev.get("type"),
                    "severity": ev.get("severity"),
                    "technique_id": ev.get("mitre"),
                    "technique_name": self.TECHNIQUES.get(ev.get("mitre"), "unmapped"),
                    "src_ip": ev.get("src_ip"),
                    "evidence": ev.get("evidence"),
                    "mapped": bool(ev.get("mitre")),
                }
            )
        return {
            "mapped_events": mapped,
            "technique_count": len({e.get("mitre") for e in events if e.get("mitre")}),
        }

    def run(self, events: list[dict]) -> dict[str, Any]:
        res = self.call_tool("map_attacks", events=events)
        return res.data or {}


class DefensiveRuleGenerationAgent(BaseAgent):
    """Generates reviewable, dry-run firewall rules (never applied to the host)."""

    def __init__(self, log):
        super().__init__("defensive-rules", "DefensiveRuleGenerationAgent", log)
        self.register("generate_rules", self._tool_generate)

    def _tool_generate(self, events: list[dict]) -> dict:
        rules: list[dict] = []
        seen: set[str] = set()
        for ev in events:
            src = ev.get("src_ip")
            if not src or src in seen:
                continue
            seen.add(src)
            if ev.get("severity") in ("critical", "high"):
                rules.append(
                    {
                        "action": "DROP",
                        "src_ip": src,
                        "reason": f"{ev.get('type')}: {ev.get('evidence', '')[:80]}",
                        "dry_run": True,
                    }
                )
            elif ev.get("severity") == "medium":
                rules.append(
                    {
                        "action": "LOG",
                        "src_ip": src,
                        "reason": f"monitor {ev.get('type')}: {ev.get('evidence', '')[:80]}",
                        "dry_run": True,
                    }
                )
        return {
            "rules": rules,
            "rule_count": len(rules),
            "format": "iptables/nftables-style dry-run (not applied)",
        }

    def run(self, events: list[dict]) -> dict[str, Any]:
        res = self.call_tool("generate_rules", events=events)
        return res.data or {}