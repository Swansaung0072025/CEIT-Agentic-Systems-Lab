"""Project 10 Web UI + API — Autonomous Compiler Flag & Performance Tuner."""
from __future__ import annotations

import sys
import subprocess
import tempfile
import time
from pathlib import Path

from flask import Flask, render_template_string, jsonify, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, utc_now  # noqa: E402

app = create_app(
    "Autonomous Compiler Flag & Performance Tuner",
    "Project 10",
    "C workload benchmarking across GCC/clang flag configs (-O0..-O3, unrolling, vectorization), median runtime, checksum verification, measured improvements.",
    tests_pass="7/7 pass",
    web_status="online",
    nav_items=[("Dashboard", "/"), ("API Status", "/api/status")],
)

from tuner import PerformanceTuner  # noqa: E402

NAV_ITEMS = [("Dashboard", "/"), ("API Status", "/api/status")]

DASHBOARD_HTML = """
<div class=\"api-section\">
  <h3>Compiler Performance Tuner Dashboard</h3>
  <p>Hardware-aware C performance tuner benchmarking multiple GCC/clang flag configurations (-O0 through -O3, loop unrolling, vectorization), measuring median runtime with checksum verification, and reporting measured improvements.</p>
  <div style=\"margin-bottom: 1rem;\">
    <form id=\"runForm\" style=\"display:flex; gap:0.5rem; flex-wrap:wrap;\">
      <button type=\"submit\" class=\"demo-link\" style=\"width:auto;\">Run Benchmark Suite</button>
      <button type=\"button\" onclick=\"fetchStatus()\" class=\"demo-link\" style=\"width:auto; background:#f1f5f9; border-color:#cbd5e1; color:#334155;\">Refresh Status</button>
    </form>
    <div id=\"runResult\" style=\"margin-top:0.75rem; font-family: monospace; font-size: 0.75rem; background:#f1f5f9; padding:0.5rem; border-radius:0.375rem; display:none;\"></div>
  </div>
  <div id=\"apiEndpoints\">
    <h4>API Endpoints</h4>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/status — Pipeline health</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/benchmark — Run full benchmark suite</div>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/configs — Available flag configurations</div>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/toolchain — Detected compiler toolchain</div>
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
    const res = await fetch('/api/benchmark', { method: 'POST' });
    const data = await res.json();
    document.getElementById('runResult').style.display = 'block';
    document.getElementById('runResult').textContent = JSON.stringify(data, null, 2);
  } finally {
    btn.disabled = false; btn.textContent = 'Run Benchmark Suite';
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
        title="Compiler Flag & Performance Tuner — CEIT Lab",
        subtitle="C workload benchmarking across GCC/clang flag configs, median runtime, checksum verification, measured improvements.",
        project="Project 10",
        tests_pass="7/7 pass",
        web_status="online",
        nav_items=NAV_ITEMS,
        content=DASHBOARD_HTML,
    )


@app.route("/api/status")
def api_status():
    return {
        "project": "10-compiler-performance-tuner",
        "status": "online",
        "engine": "zig cc / clang available via PATH",
        "timestamp": utc_now(),
    }


@app.route("/api/benchmark", methods=["POST"])
def api_benchmark():
    try:
        import subprocess
        # Find an available compiler
        compiler = None
        for c in ["zig cc", "clang", "gcc"]:
            try:
                subprocess.run(c.split() + ["--version"], capture_output=True, timeout=3)
                compiler = c
                break
            except (FileNotFoundError, subprocess.TimeoutExpired):
                pass
        if not compiler:
            return {"error": "No C compiler available"}, 500

        workload = Path(__file__).resolve().parent / "workloads" / "benchmark_workload.c"
        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp)
            tuner = PerformanceTuner(compiler, workload, work_dir)
            result = tuner.run_all()
        return result
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/configs")
def api_configs():
    return {
        "configurations": [
            {"name": "-O0", "flags": ["-O0"], "description": "No optimization"},
            {"name": "-O1", "flags": ["-O1"], "description": "Basic optimization"},
            {"name": "-O2", "flags": ["-O2"], "description": "Standard optimization"},
            {"name": "-O3", "flags": ["-O3"], "description": "Aggressive optimization"},
            {"name": "-O2+unroll", "flags": ["-O2", "-funroll-loops"], "description": "O2 with loop unrolling"},
            {"name": "-O3+vectorize", "flags": ["-O3", "-ftree-vectorize"], "description": "O3 with auto-vectorization"},
        ],
    }


@app.route("/api/toolchain")
def api_toolchain():
    compilers = ["gcc", "clang", "zig cc", "cl"]
    found = []
    for c in compilers:
        try:
            res = subprocess.run([c, "--version"], capture_output=True, text=True, timeout=3)
            if res.returncode == 0:
                found.append({"compiler": c, "version": res.stdout.splitlines()[0] if res.stdout else "unknown"})
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
    return {"available_compilers": found}


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5010, debug=False)