# Project 02 — Multi-Agent Network Intrusion Detection & Honeypot Defender

## What it is

A network security monitoring platform that analyzes traffic, detects scanning/anomalous behavior, runs an isolated honeypot with simulated vulnerable services, classifies threats, maps them to MITRE ATT&CK techniques (where evidence supports it), records attacker behavior, and generates reviewable dry-run firewall rules.

## Real vs simulated

| Piece | Status |
|---|---|
| Packet parsing / traffic analysis | REAL (parsed synthetic packets; real detection logic) |
| Traffic samples + synthetic attacks | REAL (generated packet records, replayable) |
| Honeypot services | SIMULATED (localhost TCP listeners that log connections, no real vulnerabilities exposed) |
| Firewall rules | DRY-RUN (generated to disk as reviewable iptables/nftables-style rules, never applied) |
| MITRE ATT&CK mapping | REAL (evidence-based technique mapping from observed behavior) |
| Zeek / eBPF / real NIC capture | NOT PRESENT on host — packet source is synthetic; limitation disclosed |

## Agents

- `packet_analysis.py` — PacketAnalysisAgent: parses packets, flags scans/anomalous connections.
- `threat_classification.py` — ThreatClassificationAgent: classifies events by severity/type.
- `deception.py` — DeceptionAgent: manages honeypot services, logs attacker interactions.
- `threat_intelligence.py` — ThreatIntelligenceAgent: maps events to MITRE ATT&CK techniques.
- `defensive_rules.py` — DefensiveRuleGenerationAgent: produces dry-run firewall rules.

## Run the acceptance demo

```powershell
cd C:\Users/NYAN SWAN SAUNG/CEIT-Agentic-Systems-Lab/projects/02-network-intrusion-honeypot
python demo.py
```

Scenario: replay malicious-looking traffic (port scan + suspicious requests) → detection → classification → honeypot logging → MITRE mapping → dry-run firewall rules.

## Run the tests

```powershell
python -m pytest tests/ -v
```

Tests: port-scan detection, suspicious-connection detection, threat classification, MITRE mapping, honeypot event recording, dry-run rule generation, end-to-end replay.

## Limitations

- No Zeek/eBPF/PCAP library capture on host; traffic is synthetic packet records (replayable).
- Honeypot services are simulated listeners on localhost, not real exploitable services.
- Firewall rules are dry-run file output; never applied to the host.
- All security testing stays within this local process.