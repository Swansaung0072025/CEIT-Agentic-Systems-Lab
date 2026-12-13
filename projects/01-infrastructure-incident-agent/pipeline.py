"""Project 01 — Autonomous Infrastructure & Incident Response Agent.

Pipeline:
  Triage        — detects metric/log anomalies, opens an incident
  Diagnostics   — read-only checks: recent logs, git history, port/process
  Root-Cause    — correlates metrics + logs + git changes into a hypothesis
  Remediation   — proposes a fix/rollback as a git patch (never applies it)
  Reporting     — writes the incident timeline + postmortem

Deterministic work is real (scraping, parsing, git diff, file I/O); the model
provider only advises and runs in fallback mode unless Ollama is reachable.
All remediation proposals are reviewable artifacts; nothing is applied unless
the demo explicitly performs an action and logs the result.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.config import LabConfig  # noqa: E402
from shared.tracing import setup_logging, log_event  # noqa: E402
from shared.agent_runtime import BaseAgent, ExecutionLog, ToolResult, FunctionTool  # noqa: E402
from shared.model_providers import build_provider  # noqa: E402
from shared.evaluation import results_equivalent  # noqa: E402

from service import run as run_service, STATE, ACCESS_LOG, APP_LOG  # noqa: E402
from collector import MetricsCollector  # noqa: E402
from detector import detect_anomalies  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
PROJECT_DIR = Path(__file__).resolve().parent
STATE_DIR = PROJECT_DIR / ".demo-state"
INCIDENTS_DIR = PROJECT_DIR / "incidents"


# ---------------------------------------------------------------- deterministic tools
def _run(cmd: list[str], cwd: Path | None = None, timeout: float = 10.0) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(cmd, cwd=str(cwd or REPO_ROOT), capture_output=True, text=True, timeout=timeout)
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        return -1, "", f"timeout: {exc}"


def git_log(limit: int = 10, cwd: Path | str | None = None) -> dict:
    rc, out, err = _run(["git", "log", f"--max-count={limit}", "--oneline"], cwd=cwd)
    if rc != 0:
        return {"ok": False, "error": err or "git log failed"}
    return {"ok": True, "entries": [line for line in out.splitlines() if line.strip()]}


def git_diff(cwd: Path | str | None = None) -> dict:
    rc, out, err = _run(["git", "diff"], cwd=cwd)
    if rc != 0:
        return {"ok": False, "error": err or "git diff failed"}
    return {"ok": True, "diff": out}


def git_status(cwd: Path | str | None = None) -> dict:
    rc, out, err = _run(["git", "status", "--porcelain"], cwd=cwd)
    if rc != 0:
        return {"ok": False, "error": err or "git status failed"}
    return {"ok": True, "dirty": bool(out.strip()), "files": [line for line in out.splitlines() if line.strip()]}


def tail_log(path: Path, lines: int = 50) -> dict:
    if not path.exists():
        return {"ok": False, "error": f"log not found: {path}"}
    content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return {"ok": True, "lines": content[-lines:], "total": len(content)}


def port_open(host: str = "127.0.0.1", port: int = 8701, timeout: float = 1.0) -> dict:
    import socket

    try:
        with socket.create_connection((host, port), timeout=timeout):
            return {"ok": True, "reachable": True}
    except OSError as exc:
        return {"ok": True, "reachable": False, "error": str(exc)}


# ---------------------------------------------------------------- agents
class TriageAgent(BaseAgent):
    def __init__(self, log: ExecutionLog, sink: Path):
        super().__init__("triage", "TriageAgent", log)
        self.sink = sink
        self.register("detect", FunctionTool("detect", "Run anomaly detection over scraped metrics",
                                             self._tool_detect))

    def _tool_detect(self) -> ToolResult:
        events = detect_anomalies(self.sink)
        critical = [e for e in events if e.get("severity") == "critical"]
        # Any anomaly (warning or critical) opens an incident; severity is
        # preserved in the event record for the RCA agent to weigh.
        return ToolResult(ok=True, data={
            "events": events, "critical_count": len(critical),
            "incident": bool(events),
        })

    def run(self, window_samples: int = 6) -> dict:
        # Give the collector a moment to accumulate samples, then detect.
        time.sleep(window_samples * 0.55)
        res = self.call_tool("detect")
        return res.data or {}


class DiagnosticsAgent(BaseAgent):
    def __init__(self, log: ExecutionLog, service_port: int = 8701):
        super().__init__("diagnostics", "DiagnosticsAgent", log,
                         approval_required=set())  # read-only: no approval needed
        self.service_port = service_port
        self.register("tail_app_log", FunctionTool("tail_app_log", "Read recent application log lines",
                                                   lambda n=50: tail_log(APP_LOG, n)))
        self.register("tail_access_log", FunctionTool("tail_access_log", "Read recent access-log lines",
                                                      lambda n=50: tail_log(ACCESS_LOG, n)))
        self.register("git_log", FunctionTool("git_log", "Show recent git history", lambda: git_log()))
        self.register("check_port", FunctionTool("check_port", "Check whether the service port is reachable",
                                                 lambda: port_open(port=self.service_port)))
        self.register("service_state", FunctionTool("service_state", "Read the service fault status",
                                                    lambda: _http_state()))

    def run(self) -> dict:
        results: dict[str, dict] = {}
        results["app_log"] = self.call_tool("tail_app_log", n=40).data or {}
        results["access_log"] = self.call_tool("tail_access_log", n=40).data or {}
        results["git_log"] = self.call_tool("git_log").data or {}
        results["port"] = self.call_tool("check_port").data or {}
        results["service_state"] = self.call_tool("service_state").data or {}
        return results


def _http_state() -> dict:
    import json
    import urllib.error
    import urllib.request
    try:
        with urllib.request.urlopen("http://127.0.0.1:8701/fault/status", timeout=2.0) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError) as exc:
        return {"ok": False, "error": str(exc), "reachable": False}


class RootCauseAgent(BaseAgent):
    def __init__(self, log: ExecutionLog):
        super().__init__("rca", "RootCauseAgent", log)
        self.register("hypothesize", FunctionTool("hypothesize", "Form an evidence-backed root-cause hypothesis",
                                                  self._tool_hypothesize))

    def _tool_hypothesize(self, metrics_events: list, diagnostics: dict) -> ToolResult:
        hypothesis = "undetermined"
        evidence: list[str] = []
        confidence = "low"

        state = diagnostics.get("service_state", {}) or {}
        if state.get("fault") == "latency":
            hypothesis = "service-side latency injection (simulated fault)"
            evidence.append("service reports fault=latency")
            confidence = "high"
        elif state.get("fault") == "errors":
            hypothesis = "elevated application error rate (simulated fault)"
            evidence.append("service reports fault=errors")
            confidence = "high"
        elif not state.get("reachable", True):
            hypothesis = "service process is down or not listening"
            evidence.append("service port unreachable")
            confidence = "high"
        else:
            port = diagnostics.get("port", {}) or {}
            if not port.get("reachable", True):
                hypothesis = "service port unreachable"
                evidence.append("port check failed")
                confidence = "medium"
            git = diagnostics.get("git_log", {}) or {}
            entries = git.get("entries", [])
            if entries:
                evidence.append(f"recent commits: {'; '.join(entries[:3])}")
                hypothesis = "recent deployment may have introduced a regression"
                confidence = "medium"

        for e in (metrics_events or []):
            evidence.append(f"{e.get('type')}: {e.get('detail')}")

        report = {
            "hypothesis": hypothesis,
            "confidence": confidence,
            "evidence": evidence,
            "source_metrics": metrics_events or [],
            "source_diagnostics": diagnostics,
        }
        return ToolResult(ok=True, data=report)

    def run(self, metrics_events: list, diagnostics: dict) -> dict:
        res = self.call_tool("hypothesize", metrics_events=metrics_events, diagnostics=diagnostics)
        return res.data or {}


class RemediationAgent(BaseAgent):
    def __init__(self, log: ExecutionLog, provider=None):
        super().__init__("remediation", "RemediationAgent", log,
                         approval_required={"apply_patch"})  # consequential: needs approval
        self.provider = provider
        self.register("propose_patch", FunctionTool("propose_patch",
                                                    "Generate a reviewable remediation patch (not applied)",
                                                    self._tool_propose_patch))
        self.register("apply_patch", FunctionTool("apply_patch",
                                                  "Apply a proposed patch (consequential — requires approval)",
                                                  self._tool_apply_patch))

    def _tool_propose_patch(self, hypothesis: str, evidence: list) -> ToolResult:
        # Deterministic: propose reverting the last commit as a rollback candidate.
        diff_res = git_diff()
        patch = diff_res.get("diff", "") if diff_res.get("ok") else ""
        status_res = git_status()
        proposal = {
            "action": "rollback_last_commit",
            "rationale": hypothesis,
            "evidence": evidence,
            "patch_preview": patch[:4000],
            "working_tree_dirty": bool(status_res.get("ok")) and bool(status_res.get("dirty")),
            "applied": False,
        }
        return ToolResult(ok=True, data=proposal)

    def _tool_apply_patch(self, patch_text: str) -> ToolResult:
        # Consequential: writes a patch file and attempts `git apply`. Logged
        # either way; never claims success unless `git apply` returned 0.
        patch_path = STATE_DIR / "remediation.patch"
        patch_path.parent.mkdir(parents=True, exist_ok=True)
        patch_path.write_text(patch_text, encoding="utf-8")
        rc, out, err = _run(["git", "apply", "--check", str(patch_path)])
        if rc != 0:
            return ToolResult(ok=False, data={"applied": False, "error": err or "patch check failed",
                                              "patch_file": str(patch_path)})
        rc2, out2, err2 = _run(["git", "apply", str(patch_path)])
        applied = rc2 == 0
        return ToolResult(ok=applied, data={
            "applied": applied, "patch_file": str(patch_path),
            "stdout": out2, "stderr": err2,
        })

    def run(self, hypothesis: str, evidence: list, demo_mode: bool = False) -> dict:
        res = self.call_tool("propose_patch", hypothesis=hypothesis, evidence=evidence)
        proposal = res.data or {}
        applied = False
        apply_result = None
        if demo_mode:
            apply_res = self.call_tool("apply_patch", patch_text=proposal.get("patch_preview", ""))
            apply_result = apply_res.data or {}
            applied = bool(apply_result.get("applied"))
        proposal["applied"] = applied
        proposal["apply_result"] = apply_result
        return proposal


class ReportingAgent(BaseAgent):
    def __init__(self, log: ExecutionLog):
        super().__init__("reporting", "ReportingAgent", log)
        self.register("write_report", FunctionTool("write_report",
                                                   "Write the incident postmortem to disk",
                                                   self._tool_write_report))

    def _tool_write_report(self, incident: dict) -> ToolResult:
        INCIDENTS_DIR.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = INCIDENTS_DIR / f"incident-{stamp}.md"
        lines = [
            f"# Incident Report — {stamp}",
            "",
            "## Status",
            f"- Detected: {incident.get('detected_ts', 'n/a')}",
            f"- Hypothesis: {incident.get('hypothesis', 'undetermined')} (confidence: {incident.get('confidence', 'n/a')})",
            f"- Remediation applied: {incident.get('remediation_applied', False)}",
            "",
            "## Timeline",
        ]
        for entry in incident.get("timeline", []):
            lines.append(f"- {entry.get('ts', '?')} — {entry.get('event', '')}")
        lines += [
            "",
            "## Evidence",
            *[f"- {e}" for e in incident.get("evidence", [])],
            "",
            "## Remediation proposal",
            f"- Action: {incident.get('remediation_action', 'none proposed')}",
            f"- Patch stored: {incident.get('patch_file', 'n/a')}",
            "",
            "## Notes",
            "- All metric/log samples are real measurements from the simulated service;",
            "- No remediation was applied unless `remediation_applied` is true above.",
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return ToolResult(ok=True, data={"report_path": str(path)})

    def run(self, incident: dict) -> dict:
        res = self.call_tool("write_report", incident=incident)
        return res.data or {}


# ---------------------------------------------------------------- pipeline
def run_pipeline(demo_mode: bool = False) -> dict:
    config = LabConfig()
    logger = setup_logging(name="ceit.demo01")
    exec_log = ExecutionLog(config.logs_dir / "demo01-execution.jsonl")
    provider = build_provider()  # fallback if Ollama unavailable

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    INCIDENTS_DIR.mkdir(parents=True, exist_ok=True)
    metrics_sink = STATE_DIR / "metrics.jsonl"

    # Start the simulated service + scraper.
    server = run_service(port=8701)
    collector = MetricsCollector("http://127.0.0.1:8701/metrics", metrics_sink, interval=0.5)
    collector.start()

    triage = TriageAgent(exec_log, metrics_sink)
    diagnostics = DiagnosticsAgent(exec_log)
    rca = RootCauseAgent(exec_log)
    remediation = RemediationAgent(exec_log, provider=provider)
    reporting = ReportingAgent(exec_log)

    timeline: list[dict] = []

    try:
        # 1. Baseline: service healthy.
        time.sleep(1.0)
        log_event(logger, "pipeline.baseline", status="healthy")

        # 2. Inject a latency fault — the "real outage".
        import urllib.request, json as _json
        try:
            req = urllib.request.Request("http://127.0.0.1:8701/fault/latency",
                                         data=b"", method="POST")
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                fault_resp = _json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError) as exc:
            fault_resp = {"ok": False, "error": str(exc)}
        timeline.append({"ts": time.time(), "event": f"fault injected: {fault_resp}"})
        log_event(logger, "pipeline.fault_injected", resp=fault_resp)

        # 3. Triage detects.
        triage_result = triage.run(window_samples=4)
        timeline.append({"ts": time.time(), "event": f"triage: {triage_result}"})
        log_event(logger, "pipeline.triage", result=triage_result)
        if not triage_result.get("incident"):
            return {"status": "no_incident_detected", "timeline": timeline}

        # 4. Diagnostics (read-only).
        diag = diagnostics.run()
        timeline.append({"ts": time.time(), "event": "diagnostics collected"})
        log_event(logger, "pipeline.diagnostics", result=diag)

        # 5. Root-cause hypothesis.
        rca_result = rca.run(triage_result.get("events", []), diag)
        timeline.append({"ts": time.time(), "event": f"rca: {rca_result.get('hypothesis')}"})
        log_event(logger, "pipeline.rca", result=rca_result)

        # 6. Remediation proposal (reviewable; applied only in demo_mode).
        rem = remediation.run(rca_result.get("hypothesis", ""),
                              rca_result.get("evidence", []),
                              demo_mode=demo_mode)
        timeline.append({"ts": time.time(), "event": f"remediation: applied={rem.get('applied')}"})
        log_event(logger, "pipeline.remediation", result=rem)

        # 7. Incident report.
        incident = {
            "detected_ts": time.time(),
            "hypothesis": rca_result.get("hypothesis"),
            "confidence": rca_result.get("confidence"),
            "evidence": rca_result.get("evidence", []),
            "remediation_action": rem.get("action"),
            "remediation_applied": bool(rem.get("applied")),
            "patch_file": rem.get("patch_file"),
            "timeline": timeline,
        }
        report = reporting.run(incident)
        timeline.append({"ts": time.time(), "event": f"report written: {report.get('report_path')}"})
        log_event(logger, "pipeline.report", result=report)

        return {"status": "incident_handled", "incident": incident, "report": report,
                "timeline": timeline}

    finally:
        collector.stop()
        server.shutdown()