# Project 08 — Distributed Consensus & Chaos Engineering Lab

## What it is

A real Raft consensus key-value store: **three independent node processes** (not one process pretending to be many) communicating over localhost TCP, with leader election, log replication, commit-on-majority, and crash recovery from a persisted log. A Chaos Engineering Agent injects node crashes, leader failure, network partitions, packet loss, latency, and reordering; a Cluster Monitoring Agent records state transitions; a Consistency Analysis Agent verifies safety; a Root-Cause Analysis Agent forms evidence-backed hypotheses.

## What runs where

| Piece | Real vs simulated |
|---|---|
| Raft consensus, election, replication | REAL (deterministic, tested) |
| Node processes | REAL (separate OS processes, `python raft_node.py`) |
| Inter-node network | REAL localhost TCP |
| Packet loss / latency / partition / reorder | SIMULATED at the node transport layer (no host firewall/iptables changes) |
| Clock drift | not wired (documented limitation) |
| Physical cluster / multiple machines | not claimed |

## Agents

- `raft/chaos.py` — ChaosEngineeringAgent: crash/recover nodes, partition/heal links, inject link faults.
- `raft/monitor.py` — ClusterMonitoringAgent: polls node state, records transitions.
- `raft/consistency.py` — ConsistencyAnalysisAgent: majority-replication, convergence, commit-index checks.
- `raft/rc_agent.py` — RootCauseAnalysisAgent: hypotheses from chaos + transition history.

## Run the acceptance demo

```powershell
cd C:\Users\NYAN SWAN SAUNG\CEIT-Agentic-Systems-Lab\projects\08-distributed-chaos-lab
python demo.py
```

Expected runtime: ~10–15 seconds. Output shows leader election, committed writes, leader crash survival, partition staleness, post-heal convergence, and consistency/root-cause reports.

## Run the tests

```powershell
python -m pytest tests/ -v
```

Six tests: single-node election, exactly-one-leader (no split brain), majority replication, committed-data survival after leader crash, partition-then-heal convergence.

## Limitations

- Single host, loopback TCP only — no multi-machine network behavior.
- No clock-drift injection yet (simulated logical clock not implemented).
- No WAL truncation/compaction; log file grows with every entry.
- Client writes are fire-and-once with retries bounded by RPC timeout; an acknowledged write is guaranteed committed on majority, an unacknowledged write may or may not be (standard Raft).