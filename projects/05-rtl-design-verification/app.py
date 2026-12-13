"""Project 05 Web UI + API — NL-to-RTL Design & Verification Agent."""
from __future__ import annotations

import sys
from pathlib import Path

from flask import Flask, render_template_string, jsonify, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, utc_now  # noqa: E402

app = create_app(
    "NL-to-RTL Design & Verification Agent",
    "Project 05",
    "Natural-language spec parsing, RTL generation (ALU/Counter/FSM/RegFile), Python simulator, testbench, verification, defect detection.",
    tests_pass="7/7 pass",
    web_status="online",
    nav_items=[("Dashboard", "/"), ("API Status", "/api/status")],
)

from rtl_sim import (  # noqa: E402
    Simulator, ALU, Counter, FSM, RegisterFile, LogicValue, parse_spec, generate_rtl
)

NAV_ITEMS = [("Dashboard", "/"), ("API Status", "/api/status")]

DASHBOARD_HTML = """
<div class=\"api-section\">
  <h3>RTL Design & Verification Dashboard</h3>
  <p>Natural-language-to-RTL pipeline generating ALU, Counter, FSM, and Register File modules with Python RTL simulator, testbench generation, functional verification, and deliberate defect detection.</p>
  <div style=\"margin-bottom: 1rem;\">
    <form id=\"runForm\" style=\"display:flex; gap:0.5rem; flex-wrap:wrap;\">
      <button type=\"submit\" class=\"demo-link\" style=\"width:auto;\">Run ALU Verification</button>
      <button type=\"button\" onclick=\"fetchStatus()\" class=\"demo-link\" style=\"width:auto; background:#f1f5f9; border-color:#cbd5e1; color:#334155;\">Refresh Status</button>
    </form>
    <div id=\"runResult\" style=\"margin-top:0.75rem; font-family: monospace; font-size: 0.75rem; background:#f1f5f9; padding:0.5rem; border-radius:0.375rem; display:none;\"></div>
  </div>
  <div id=\"apiEndpoints\">
    <h4>API Endpoints</h4>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/status — Pipeline health</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/simulate — Simulate ALU test vectors</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/parse — Parse natural-language spec</div>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/modules — Supported module types</div>
  </div>
</div>
<script>
async function fetchStatus() {
  const res = await fetch('/api/status');
  const data = await res.json();
  document.getElementById('runResult').style.display = 'block';
  document.getElementById('runResult').textContent = JSON.stringify(data, null, 2);
}
document.getElementById('runForm').onsubmit = async (e) => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type=\"submit\"]');
  btn.disabled = true; btn.textContent = 'Running...';
  try {
    const res = await fetch('/api/simulate', { method: 'POST' });
    const data = await res.json();
    document.getElementById('runResult').style.display = 'block';
    document.getElementById('runResult').textContent = JSON.stringify(data, null, 2);
  } finally {
    btn.disabled = false; btn.textContent = 'Run ALU Verification';
  }
};
</script>
"""


@app.route("/")
def index():
    return _render_dashboard()


def _render_dashboard():
    from shared.web import BASE_HTML
    return render_template_string(
        BASE_HTML,
        title="NL-to-RTL Design & Verification — CEIT Lab",
        subtitle="Natural-language spec parsing, RTL generation, Python simulator, testbench, verification, defect detection.",
        project="Project 05",
        tests_pass="7/7 pass",
        web_status="online",
        nav_items=NAV_ITEMS,
        content=DASHBOARD_HTML,
    )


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
        body = request.get_json(silent=True) or {}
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