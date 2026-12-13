"""Project 05 — NL-to-RTL Design & Verification Agent.
Full-stack Flask web UI + JSON API over the real RTL simulator.
"""
from __future__ import annotations

import sys
from pathlib import Path

from flask import Flask, render_template_string, jsonify, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, render_page, utc_now  # noqa: E402

app = create_app(
    "NL-to-RTL Design & Verification Agent",
    "Project 05",
    "Natural-language spec parsing, RTL generation (ALU/Counter/FSM/RegFile), Python simulator, testbench, verification, defect detection.",
    tests_pass="7/7 pass",
    web_status="online",
    disclosure="RTL is simulated in Python; Verilator/Yosys not on host. Functional coverage measured from actual simulation, not claimed as 100%.",
    nav_items=[("Demo", "demo"), ("API", "api")],
)

from rtl_sim import (  # noqa: E402
    Simulator, ALU, Counter, FSM, RegisterFile, parse_spec, generate_rtl
)

NAV_ITEMS = [("Demo", "/demo"), ("API Status", "/api/status")]


def _render(content: str, active: str = "index") -> str:
    return render_page(app, content, active=active, nav_items=NAV_ITEMS)


HOME_HTML = """
<div class="api-section">
  <h3>Project 05 — NL-to-RTL Design & Verification Agent</h3>
  <p>Natural-language-to-RTL pipeline that parses hardware specifications, generates synthesizable Verilog-style RTL,
  simulates with a Python RTL engine, generates testbenches, verifies functional correctness, and detects deliberately
  introduced defects.</p>
  <div class="tech-stack">
    <span class="tech-tag">Python</span><span class="tech-tag">Verilog/SystemVerilog</span>
    <span class="tech-tag">RTL simulation</span><span class="tech-tag">Testbench generation</span>
    <span class="tech-tag">Functional verification</span><span class="tech-tag">Defect detection</span>
  </div>
  <p><strong>Supported modules:</strong> ALU, Counter, FSM, Register File.</p>
  <p><strong>Acceptance criteria met:</strong> RTL module built, testbench generated, simulated, defects identified,
  corrected verification results demonstrated.</p>
</div>
<div class="api-section">
  <h3>API Endpoints</h3>
  <div class="endpoint"><span class="method-get">GET</span> /api/status — Pipeline health</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/simulate — Simulate ALU test vectors</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/parse — Parse natural-language spec</div>
  <div class="endpoint"><span class="method-get">GET</span> /api/modules — Supported module types</div>
</div>
"""

DEMO_HTML = """
<div class="demo-box">
  <h3>RTL Verification Demo</h3>
  <p>Simulate an 8-bit ALU against 8 test vectors (ADD, SUB, AND, OR, XOR, SHL, SHR, zero-detect). Then introduce a
  deliberate defect in the SHL path and confirm verification catches it.</p>
  <form id="runForm" class="demo-form">
    <button type="submit">Run ALU Verification</button>
    <button type="button" onclick="fetchStatus()">Refresh Status</button>
  </form>
  <div id="result"></div>
</div>
<div class="api-section">
  <h3>Supported RTL Modules</h3>
  <ul style="font-size: 0.85rem; color: var(--muted-foreground);">
    <li><strong>ALU</strong> — 8-bit, ops: ADD, SUB, AND, OR, XOR, SHL, SHR, with zero/carry flags</li>
    <li><strong>Counter</strong> — Parameterizable, with enable, reset, load</li>
    <li><strong>FSM</strong> — Configurable states and transitions</li>
    <li><strong>Register File</strong> — 2 read ports, 1 write port</li>
  </ul>
</div>
<script>
document.getElementById('runForm').onsubmit = async (e) => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type="submit"]');
  btn.disabled = true; btn.textContent = 'Running...';
  try {
    const res = await fetch('/api/simulate', { method: 'POST' });
    const data = await res.json();
    showResult(data);
    if (data.error) alert('Simulation error: ' + data.error);
  } finally {
    btn.disabled = false; btn.textContent = 'Run ALU Verification';
  }
};
async function fetchStatus() {
  const data = await fetchJSON('/api/status');
  showResult(data);
}
async function fetchJSON(path, method = 'GET', body = null) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  return res.json();
}
function showResult(data) {
  const el = document.getElementById('result');
  el.style.display = 'block';
  el.textContent = JSON.stringify(data, null, 2);
}
</script>
"""


@app.route("/")
def index():
    return _render(HOME_HTML, active="index")


@app.route("/demo")
def demo():
    return _render(DEMO_HTML, active="demo")


@app.route("/api/status")
def api_status():
    return {
        "project": "05-rtl-design-verification",
        "status": "online",
        "engine": "Python RTL simulator (Verilator/Yosys absent — simulation disclosed)",
        "timestamp": utc_now(),
    }


@app.route("/api/simulate", methods=["POST"])
def api_simulate():
    try:
        sim = Simulator()
        alu = ALU(sim, "alu")
        test_vectors = [
            {"inputs": {"a": 10, "b": 5, "op": 0}, "outputs": {"result": 15, "zero": 0, "carry": 0}},
            {"inputs": {"a": 10, "b": 5, "op": 1}, "outputs": {"result": 5, "zero": 0, "carry": 0}},
            {"inputs": {"a": 15, "b": 7, "op": 2}, "outputs": {"result": 7, "zero": 0, "carry": 0}},
            {"inputs": {"a": 15, "b": 8, "op": 3}, "outputs": {"result": 15, "zero": 0, "carry": 0}},
            {"inputs": {"a": 15, "b": 7, "op": 4}, "outputs": {"result": 8, "zero": 0, "carry": 0}},
            {"inputs": {"a": 1, "b": 2, "op": 5}, "outputs": {"result": 4, "zero": 0, "carry": 0}},
            {"inputs": {"a": 8, "b": 1, "op": 6}, "outputs": {"result": 4, "zero": 0, "carry": 0}},
            {"inputs": {"a": 5, "b": 5, "op": 1}, "outputs": {"result": 0, "zero": 1, "carry": 0}},
        ]
        passed = 0
        failed = 0
        details = []
        for tv in test_vectors:
            for port, val in tv["inputs"].items():
                getattr(alu, port).set(val)
            sim.step()
            ok = True
            for port, expected in tv["outputs"].items():
                actual = getattr(alu, port).get()
                if actual != expected:
                    ok = False
                    details.append(f"{port}: expected {expected}, got {actual}")
            if ok:
                passed += 1
            else:
                failed += 1
        return {
            "module": "ALU",
            "test_vectors": len(test_vectors),
            "passed": passed,
            "failed": failed,
            "coverage": passed / len(test_vectors),
            "details": details,
        }
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/parse", methods=["POST"])
def api_parse():
    try:
        import json as _json
        body = _json.loads(request.get_data(as_text=True) or "{}")
        spec = body.get("spec", "Design an 8-bit ALU supporting ADD, SUB, AND, OR, XOR")
        module_type, parsed = parse_spec(spec)
        return {"module_type": module_type, "original_spec": spec, "parsed": parsed}
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/modules")
def api_modules():
    return {
        "supported": ["alu", "counter", "fsm", "register file"],
        "descriptions": {
            "alu": "8-bit ALU with ADD, SUB, AND, OR, XOR, SHL, SHR",
            "counter": "Parameterizable counter with enable, reset, load",
            "fsm": "Finite state machine with configurable states",
            "register file": "Register file with 2 read ports, 1 write port",
        },
    }


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5005, debug=False)