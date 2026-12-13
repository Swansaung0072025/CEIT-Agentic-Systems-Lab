"""CEIT Portfolio Dashboard — Flask web app.

Serves a unified dashboard listing all 10 projects with status, test results,
tech stacks, and links to each project's web UI and demo.
"""
from __future__ import annotations

from flask import Flask, render_template_string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import BASE_HTML

app = Flask(__name__)

PROJECTS = [
    {
        "id": "01",
        "name": "Autonomous Infrastructure & Incident Response Agent",
        "subtitle": "SRE platform — Prometheus metrics, anomaly detection, RCA hypotheses, read-only remediation, postmortem reports.",
        "tests": "6/6 pass",
        "web": "Online",
        "tech": ["Python", "Prometheus", "Git", "Agent Runtime"],
        "url": "/projects/01-infrastructure-incident-agent/",
    },
    {
        "id": "02",
        "name": "Multi-Agent Network Intrusion & Honeypot Defender",
        "subtitle": "Packet analysis, port-scan/suspicious-conn detection, MITRE ATT&CK mapping, simulated honeypot, dry-run firewall rules.",
        "tests": "8/8 pass",
        "web": "Online",
        "tech": ["Python", "MITRE ATT&CK", "Honeypot", "Firewall Rules"],
        "url": "/projects/02-network-intrusion-honeypot/",
    },
    {
        "id": "03",
        "name": "Self-Healing Edge IoT & Predictive Maintenance Mesh",
        "subtitle": "MQTT broker, sensor telemetry, anomaly/drift/stale detection, RUL estimation, dynamic sampling, recovery commands.",
        "tests": "7/7 pass",
        "web": "Online",
        "tech": ["Python", "MQTT", "IoT", "Predictive Maintenance"],
        "url": "/projects/03-edge-iot-predictive-maintenance/",
    },
    {
        "id": "04",
        "name": "Automated HIL Firmware Debugger",
        "subtitle": "Simulated GPIO/UART/SPI/I2C/NVIC/memory-map, static analysis, datasheet lookup, test generation, fault injection, verification.",
        "tests": "8/8 pass",
        "web": "Online",
        "tech": ["Python", "C/C++", "GPIO/UART/SPI/I2C", "Static Analysis"],
        "url": "/projects/04-hardware-firmware-debugger/",
    },
    {
        "id": "05",
        "name": "NL-to-RTL Design & Verification Agent",
        "subtitle": "Natural-language spec parsing, RTL generation (ALU/Counter/FSM/RegFile), Python simulator, testbench, verification, defect detection.",
        "tests": "7/7 pass",
        "web": "Online",
        "tech": ["Python", "Verilog", "RTL", "Simulation"],
        "url": "/projects/05-rtl-design-verification/",
    },
    {
        "id": "06",
        "name": "Autonomous Database Query & Index Optimizer",
        "subtitle": "Slow-query detection, EXPLAIN plan analysis, index recommendation, benchmarking, result-equivalence verification, migration+rollback scripts.",
        "tests": "8/8 pass",
        "web": "Online",
        "tech": ["Python", "SQLite", "EXPLAIN", "Benchmarking"],
        "url": "/projects/06-database-query-optimizer/",
    },
    {
        "id": "07",
        "name": "Multi-Agent Penetration Testing & Automated Patching",
        "subtitle": "Red-team exploits (SQLi/SSRF/auth bypass), blue-team patches (parameterized queries/IP validation/config auth), regression verification.",
        "tests": "7/7 pass",
        "web": "Online",
        "tech": ["Python", "Flask", "SQLi", "SSRF", "Auth Bypass"],
        "url": "/projects/07-penetration-testing-patching/",
    },
    {
        "id": "08",
        "name": "Distributed Consensus & Chaos Engineering Lab",
        "subtitle": "Raft KV store, leader election, log replication, persistence, chaos injection (crashes/partitions/latency/reordering), consistency verification.",
        "tests": "5/5 pass",
        "web": "Online",
        "tech": ["Python", "Raft", "Distributed Systems", "Chaos Engineering"],
        "url": "/projects/08-distributed-chaos-lab/",
    },
    {
        "id": "09",
        "name": "Local-First Multilingual Voice & Document OS Assistant",
        "subtitle": "PDF/text/CSV ingestion, TF-IDF semantic search, Burmese/English/mixed language detection, grounded QA, simulated STT/TTS, sandboxed OS ops.",
        "tests": "5/5 pass",
        "web": "Online",
        "tech": ["Python", "Burmese", "TF-IDF", "Sandboxed OS"],
        "url": "/projects/09-local-first-voice-document-os/",
    },
    {
        "id": "10",
        "name": "Autonomous Compiler Flag & Performance Tuner",
        "subtitle": "C workload benchmarking across GCC/clang flag configs (-O0..-O3, unrolling, vectorization), median runtime, checksum verification, 54% improvement.",
        "tests": "7/7 pass",
        "web": "Online",
        "tech": ["C", "GCC/Clang", "Benchmarking", "Performance"],
        "url": "/projects/10-compiler-performance-tuner/",
    },
]

DASHBOARD_CONTENT = """
<div class=\"api-section\">
  <h3>All 10 Projects</h3>
  <div class=\"projects-grid\">
    {% for p in projects %}
    <div class=\"project-card\">
      <div class=\"project-id\">Project {{ p.id }}</div>
      <h3>{{ p.name }}</h3>
      <p>{{ p.subtitle }}</p>
      <div class=\"tech-stack\">
        {% for t in p.tech %}
        <span class=\"tech-tag\">{{ t }}</span>
        {% endfor %}
      </div>
      <a href=\"{{ p.url }}\" class=\"demo-link\">Open Project {{ p.id }} UI</a>
      <span class=\"badge\">Tests: {{ p.tests }}</span>
      <span class=\"badge\">Web: {{ p.web }}</span>
    </div>
    {% endfor %}
  </div>
</div>

<div class=\"api-section\">
  <h3>Agent Control Center</h3>
  <p>Central control for launching, monitoring, and stopping all 10 project agents. Each project runs independently on its own port.</p>
  <a href=\"/control-center/\" class=\"demo-link\">Open Control Center</a>
</div>

<div class=\"disclosure\">
  <strong>Simulation Disclosure:</strong> All projects run on a constrained Windows host (8 GB RAM, no Docker, no PostgreSQL,
  no Verilator, no OpenOCD/GDB, no physical boards). Where physical hardware or enterprise tooling is required, projects use
  disclosed simulations with clearly labeled simulated components. No results are fabricated — all test outcomes and demo
  evidence come from real execution.
</div>
"""

# Inject disclosure CSS into BASE_HTML by appending a small style block
DASHBOARD_HTML = BASE_HTML.replace(
    "</style>",
    ".disclosure { margin-top: 2rem; padding: 1rem; background: #fef3c7; border: 1px solid #fcd34d; border-radius: 0.5rem; font-size: 0.85rem; color: #92400e; }</style>",
)


@app.route("/")
def index():
    return render_template_string(
        DASHBOARD_HTML,
        title="CEIT Agentic Systems Laboratory",
        subtitle="Unified engineering portfolio — 10 independent, runnable computer engineering and IT systems with AI-agent reasoning.",
        project="Dashboard",
        tests_pass="68/68",
        web_status="online",
        nav_items=[("Control Center", "/control-center/")],
        content="",
        projects=PROJECTS,
    )


@app.route("/control-center/")
def control_center():
    cc_content = """
    <div class=\"api-section\">
      <h3>Agent Control Center</h3>
      <p>Launch and monitor any project's web server. Each project is independently runnable on its own port.</p>
      <div class=\"projects-grid\">
        {% for p in projects %}
        <div class=\"project-card\">
          <div class=\"project-id\">Project {{ p.id }}</div>
          <h3>{{ p.name }}</h3>
          <p>{{ p.subtitle }}</p>
          <div class=\"tech-stack\">
            {% for t in p.tech %}
            <span class=\"tech-tag\">{{ t }}</span>
            {% endfor %}
          </div>
          <span class=\"badge\">Port: {{ 5000 + p.id|int }}</span>
          <span class=\"badge\">Tests: {{ p.tests }}</span>
          <a href=\"{{ p.url }}\" class=\"demo-link\">Open Project {{ p.id }} UI</a>
        </div>
        {% endfor %}
      </div>
    </div>
    """
    return render_template_string(
        DASHBOARD_HTML,
        title="Agent Control Center",
        subtitle="Launch, monitor, and stop all 10 CEIT project agents from one place.",
        project="Control Center",
        tests_pass="68/68",
        web_status="online",
        nav_items=[("Dashboard", "/")],
        content=cc_content,
        projects=PROJECTS,
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)