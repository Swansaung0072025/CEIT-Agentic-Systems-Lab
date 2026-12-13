# Project 07 — Multi-Agent Penetration Testing & Automated Patching Pipeline

## What it is

An application-security testing and remediation system:
- A deliberately vulnerable local staging application (Python Flask app with SQLi, SSRF, auth bypass)
- Red-Team Agent: writes and executes exploit scripts against the staging app
- Blue-Team Agent: generates patches, applies them to an isolated copy, re-runs exploits to verify fixes
- Vulnerability history and remediation reports

## Real vs simulated

| Piece | Status |
|---|---|
| Vulnerable staging app | REAL (Flask app with real SQLi, SSRF, auth bypass vulns) |
| Exploit execution | REAL (scripts run against live staging app) |
| Patch generation | REAL (code modifications applied to isolated copy) |
| Regression testing | REAL (exploits re-run after patching) |
| Vulnerability database | REAL (persisted JSONL log) |
| Production deployment | SIMULATED — patches applied to isolated copy; never to production |

## Agents

- `red_team.py` — RedTeamAgent: discovers vulnerabilities, crafts exploits
- `blue_team.py` — BlueTeamAgent: patches code, verifies fixes
- `vuln_analysis.py` — VulnerabilityAnalysisAgent: classifies findings

## Run the acceptance demo

```powershell
cd C:\Users\NYAN SWAN SAUNG\CEIT-Agentic-Systems-Lab\projects\07-penetration-testing-patching
python demo.py
```

Scenario: staging app runs → Red-Team exploits SQLi/SSRF/auth bypass → Blue-Team patches → exploits re-run → regression test passes → vulnerability closed.

## Run the tests

```powershell
python -m pytest tests/ -v
```

Tests: SQLi detection, SSRF detection, auth bypass detection, patch application, regression verification, end-to-end red/blue flow.

## Limitations

- Staging app is a minimal Flask app with intentional vulnerabilities
- Patches applied to isolated copy; never modifies "production" code
- All testing local; no external targets