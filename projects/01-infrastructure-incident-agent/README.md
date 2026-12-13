# Project 01 — Autonomous Infrastructure & Incident Response Agent

## What it is

An SRE incident-response pipeline driven by real measurements from a simulated service:

- **service.py** — local HTTP service with `/healthz`, a Prometheus-style `/metrics`
  endpoint, and injectable faults (latency / errors / crash / recover).
- **collector.py** — scrapes `/metrics` every 0.5s into a JSONL telemetry sink
  (`source="prometheus"` on every sample).
- **detector.py** — threshold-based anomaly detection over real scraped samples
  (high latency, high error rate, service down).
- **pipeline.py** — five agents sharing the shared agent runtime:
  - `TriageAgent` — detects anomalies, opens an incident.
  - `DiagnosticsAgent` — read-only evidence: app/access logs, git log, port reachability,
    service fault status.
  - `RootCauseAgent` — correlates metrics + diagnostics into an evidence-backed hypothesis.
  - `RemediationAgent` — proposes a rollback patch as a reviewable artifact (`git diff` saved
    to `remediation.patch`); `git apply` is attempted **only** in `--apply` mode and the real
    result is logged. Nothing is claimed as fixed unless `git apply` returned 0.
  - `ReportingAgent` — writes the incident timeline + postmortem to `incidents/`.

## Real vs simulated

| Piece | Status |
|---|---|
| Service process, /metrics, faults | REAL (local TCP test double) |
| Metric scraping, anomaly detection | REAL (measured samples) |
| Log tailing, git log/diff, port checks | REAL filesystem/git operations |
| Remediation patch | REAL `git diff` output; `git apply --check` + `git apply` attempted only with `--apply` |
| Production Prometheus/GitHub integration | SIMULATED (labeled; no external systems touched) |
| Remediation claimed as performed | NEVER unless `git apply` exit code 0 |

## Run the acceptance demo

```powershell
cd C:\Users\NYAN SWAN SAUNG\CEIT-Agentic-Systems-Lab\projects\01-infrastructure-incident-agent
python demo.py
```

Expected: fault injected → triage detects → diagnostics → hypothesis → patch proposed (not applied) → postmortem written.

With patch application attempted:

```powershell
python demo.py --apply
```

The patch result (applied or rejected) is logged honestly; a rejected patch leaves the tree untouched.

## Run the tests

```powershell
python -m pytest tests/ -v
```

Six tests: real-metrics latency detection, service-down detection, no false positives when
healthy, port reachability, real git tooling, and full pipeline producing a report with
`remediation_applied == false`.

## Limitations

- Single-host, loopback-only service; no real Prometheus/GitHub/Kubernetes integration.
- Remediation is a generic "revert last commit" proposal derived from `git diff`, not a
  fault-specific fix.
- Model provider runs in fallback mode unless Ollama is reachable (`CEIT_MODEL_PROVIDER=ollama`).