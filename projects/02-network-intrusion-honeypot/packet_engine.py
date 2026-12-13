"""Synthetic packet engine for Project 02.

Generates replayable packet records (dicts) representing normal and malicious-looking
traffic, and provides a lightweight parser. No PCAP library or Zeek on this host;
packets are synthetic but the analysis logic is real.
"""
from __future__ import annotations

import random
import time
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Packet:
    ts: float
    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    proto: str  # tcp, udp, icmp
    flags: str  # S, SA, A, F, etc. for TCP
    payload_len: int
    payload: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


# Common ports often targeted in scans/recon.
SCAN_PORTS = [
    21, 22, 23, 25, 53, 80, 110, 135, 139, 443, 445, 1433, 3306, 3389, 5432, 5900, 8080,
    8443, 9000, 9090, 9200,  # additional ports to reach 20+
]
SUSPICIOUS_PORTS = [4444, 31337, 12345, 27374, 6667]  # common backdoor/C2 ports


def syn_packet(src: str, dst: str, port: int) -> Packet:
    return Packet(
        ts=time.time(),
        src_ip=src,
        dst_ip=dst,
        src_port=random.randint(1024, 65535),
        dst_port=port,
        proto="tcp",
        flags="S",
        payload_len=0,
    )


def http_request(src: str, dst: str, path: str = "/") -> Packet:
    return Packet(
        ts=time.time(),
        src_ip=src,
        dst_ip=dst,
        src_port=random.randint(1024, 65535),
        dst_port=80,
        proto="tcp",
        flags="A",
        payload_len=len(path),
        payload=f"GET {path} HTTP/1.1",
    )


def normal_traffic(src: str, dst: str) -> Packet:
    return http_request(src, dst, path="/index.html")


def generate_scan_traffic(attacker: str, target: str, count: int = 20) -> list[Packet]:
    """Simulate a port scan: many SYN packets to consecutive ports from one source."""
    return [syn_packet(attacker, target, p) for p in SCAN_PORTS[:count]]


def generate_suspicious_traffic(attacker: str, target: str) -> list[Packet]:
    """Simulate suspicious connections to backdoor/C2 ports and odd HTTP paths."""
    pkts: list[Packet] = []
    for port in SUSPICIOUS_PORTS:
        pkts.append(syn_packet(attacker, target, port))
    for path in ("/admin", "/.env", "/wp-config.php", "/shell.php", "/etc/passwd"):
        pkts.append(http_request(attacker, target, path=path))
    return pkts


def generate_normal_traffic(src: str, dst: str, count: int = 10) -> list[Packet]:
    return [normal_traffic(src, dst) for _ in range(count)]


def replay_packets(packets: list[Packet]) -> list[dict]:
    """Replay packets through an analyzer: returns list of packet dicts in order."""
    return [p.to_dict() for p in packets]