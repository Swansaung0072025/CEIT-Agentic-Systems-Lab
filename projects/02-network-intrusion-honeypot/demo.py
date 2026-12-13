"""End-to-end demo for Project 02.

Scenario (acceptance criteria):
  1. Generate replayable malicious-looking traffic (port scan + suspicious requests)
     and normal traffic.
  2. Packet Analysis Agent detects port scan + suspicious connections.
  3. Threat Classification Agent classifies by severity.
  4. Threat Intelligence Agent maps events to MITRE ATT&CK techniques.
  5. Deception Agent runs a honeypot; malicious traffic connects and is logged.
  6. Defensive Rule Generation Agent produces dry-run firewall rules (never applied).
  7. Demonstrate detection, classification, event recording, and proposed rules.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.agent_runtime import ExecutionLog  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from packet_engine import (  # noqa: E402
    generate_normal_traffic,
    generate_scan_traffic,
    generate_suspicious_traffic,
    replay_packets,
)
from honeypot import Honeypot  # noqa: E402
from agents import (  # noqa: E402
    PacketAnalysisAgent,
    ThreatClassificationAgent,
    ThreatIntelligenceAgent,
    DeceptionAgent,
    DefensiveRuleGenerationAgent,
)


def main() -> None:
    data_dir = Path(__file__).resolve().parent / ".demo-state"
    data_dir.mkdir(parents=True, exist_ok=True)
    log = ExecutionLog(data_dir / "exec.jsonl")

    attacker = "10.0.0.99"
    target = "192.168.1.10"

    # 1. Generate traffic: normal + port scan + suspicious requests.
    packets = (
        generate_normal_traffic("192.168.1.5", target, count=5)
        + generate_scan_traffic(attacker, target, count=20)
        + generate_suspicious_traffic(attacker, target)
    )
    replayed = replay_packets(packets)
    print(f"[demo] replayed {len(replayed)} packets")

    # 2. Packet analysis.
    pa = PacketAnalysisAgent(log)
    det = pa.run(replayed)
    print(json.dumps(det, indent=2))
    scans = det["port_scans"]
    suspicious = det["suspicious_connections"]
    anomalies = det["anomalies"]
    assert any(e["type"] == "port_scan" for e in scans), "port scan not detected"
    assert any(e["type"] == "suspicious_connection" for e in suspicious), "suspicious connection not detected"
    print(f"[demo] detected {len(scans)} scan(s), {len(suspicious)} suspicious connection(s), {len(anomalies)} anomaly(ies)")

    # 3. Threat classification.
    all_events = scans + suspicious + anomalies
    tc = ThreatClassificationAgent(log)
    cls = tc.run(all_events)
    print(json.dumps(cls, indent=2))

    # 4. Threat intelligence / MITRE mapping.
    ti = ThreatIntelligenceAgent(log)
    mapped = ti.run(all_events)
    print(json.dumps(mapped, indent=2))
    assert mapped["technique_count"] >= 1, "no MITRE techniques mapped"

    # 5. Deception / honeypot: run honeypot and let attacker connect.
    hp = Honeypot()
    de = DeceptionAgent(hp, log)
    de.call_tool("start_honeypot")
    # Simulate attacker connecting to honeypot services.
    import socket

    for port in (19021, 19080, 19022):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2.0) as sock:
                sock.sendall(b"probe\n")
                try:
                    sock.recv(4096)
                except OSError:
                    pass
        except OSError:
            pass
    time.sleep(0.5)
    ci = de.call_tool("collect_interactions")
    ci_data = ci.data
    print(json.dumps(ci_data, indent=2))
    assert ci_data["interaction_count"] >= 1, "honeypot recorded no interactions"

    # 6. Defensive rule generation (dry-run, not applied).
    dr = DefensiveRuleGenerationAgent(log)
    rules = dr.run(all_events)
    print(json.dumps(rules, indent=2))
    assert rules["rule_count"] >= 1, "no defensive rules generated"
    assert all(r.get("dry_run") for r in rules["rules"]), "rules not marked dry-run"

    print("[demo] PASS — detection, classification, MITRE mapping, honeypot logging, dry-run rules")


if __name__ == "__main__":
    main()