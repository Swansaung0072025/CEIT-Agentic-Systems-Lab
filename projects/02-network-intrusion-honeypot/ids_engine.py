"""Intrusion detection engine: port-scan detection, suspicious-connection detection,
anomaly scoring over replayed packet records."""
from __future__ import annotations

from collections import defaultdict
from typing import Any


def detect_port_scans(packets: list[dict], threshold: int = 10) -> list[dict]:
    """Group SYN packets by source IP; flag sources that scan many distinct ports."""
    syn_by_src: dict[str, set[int]] = defaultdict(set)
    for p in packets:
        if p.get("proto") == "tcp" and p.get("flags") == "S":
            syn_by_src[p["src_ip"]].add(p["dst_port"])
    events: list[dict] = []
    for src, ports in syn_by_src.items():
        if len(ports) >= threshold:
            events.append(
                {
                    "type": "port_scan",
                    "severity": "high",
                    "src_ip": src,
                    "distinct_ports": len(ports),
                    "ports": sorted(ports),
                    "evidence": f"{len(ports)} distinct destination ports contacted with SYN from {src}",
                    "mitre": "T1046",  # Network Service Scanning
                }
            )
    return events


def detect_suspicious_connections(packets: list[dict]) -> list[dict]:
    """Flag connections to known backdoor/C2 ports and suspicious HTTP paths."""
    events: list[dict] = []
    suspicious_ports = {4444, 31337, 12345, 27374, 6667}
    suspicious_paths = ("/admin", "/.env", "/wp-config.php", "/shell.php", "/etc/passwd")
    for p in packets:
        if p.get("proto") == "tcp" and p.get("dst_port") in suspicious_ports:
            events.append(
                {
                    "type": "suspicious_connection",
                    "severity": "critical",
                    "src_ip": p["src_ip"],
                    "dst_ip": p["dst_ip"],
                    "dst_port": p["dst_port"],
                    "evidence": f"connection to backdoor/C2 port {p['dst_port']} from {p['src_ip']}",
                    "mitre": "T1219",  # Remote Access Software / C2
                }
            )
        if p.get("payload") and any(path in p["payload"] for path in suspicious_paths):
            events.append(
                {
                    "type": "suspicious_request",
                    "severity": "high",
                    "src_ip": p["src_ip"],
                    "dst_ip": p["dst_ip"],
                    "dst_port": p.get("dst_port"),
                    "payload": p["payload"],
                    "evidence": f"suspicious path requested from {p['src_ip']}: {p['payload']}",
                    "mitre": "T1190",  # Exploit Public-Facing Application
                }
            )
    return events


def detect_anomaly(packets: list[dict]) -> list[dict]:
    """Baseline anomaly: sudden spike in connection volume from a single source."""
    counts: dict[str, int] = defaultdict(int)
    for p in packets:
        counts[p["src_ip"]] += 1
    if not counts:
        return []
    mean = sum(counts.values()) / len(counts)
    events: list[dict] = []
    for src, count in counts.items():
        if mean > 0 and count > mean * 3 and count >= 10:
            events.append(
                {
                    "type": "traffic_spike",
                    "severity": "medium",
                    "src_ip": src,
                    "count": count,
                    "baseline_mean": round(mean, 1),
                    "evidence": f"{src} generated {count} connections vs mean {mean:.1f}",
                    "mitre": "T1499",  # Endpoint Denial of Service (possible)
                }
            )
    return events


def analyze(packets: list[dict]) -> dict[str, Any]:
    """Run all detectors; returns every detected event."""
    return {
        "packets_analyzed": len(packets),
        "port_scans": detect_port_scans(packets),
        "suspicious_connections": detect_suspicious_connections(packets),
        "anomalies": detect_anomaly(packets),
    }