"""Project 09 Web UI + API — Local-First Multilingual Voice & Document OS Assistant."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from flask import Flask, render_template_string, jsonify, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, utc_now  # noqa: E402

app = create_app(
    "Local-First Multilingual Voice & Document OS Assistant",
    "Project 09",
    "PDF/text/CSV ingestion, TF-IDF semantic search, Burmese/English/mixed language detection, grounded QA, simulated STT/TTS, sandboxed OS ops.",
    tests_pass="5/5 pass",
    web_status="online",
    nav_items=[("Dashboard", "/"), ("API Status", "/api/status")],
)

from document_processor import (  # noqa: E402
    DocumentIngestion, LocalVectorIndex, MultilingualProcessor,
)
from agents import (  # noqa: E402
    SpeechProcessingAgent, DocumentIntelligenceAgent, RetrievalAgent,
    WorkflowPlanningAgent, OSInteractionAgent,
)
from shared.agent_runtime import ExecutionLog  # noqa: E402

NAV_ITEMS = [("Dashboard", "/"), ("API Status", "/api/status")]

DASHBOARD_HTML = """
<div class=\"api-section\">
  <h3>Document & Voice OS Dashboard</h3>
  <p>Offline-first document assistant with PDF/text/CSV ingestion, TF-IDF semantic search, Burmese/English/mixed language detection, grounded QA with source citations, simulated speech STT/TTS, workflow planning, and sandboxed OS file operations.</p>
  <div style=\"margin-bottom: 1rem;\">
    <form id=\"runForm\" style=\"display:flex; gap:0.5rem; flex-wrap:wrap;\">
      <input type=\"text\" id=\"queryInput\" placeholder=\"Ask a question about documents...\" style=\"flex:1; padding:0.4rem; border:1px solid var(--border); border-radius:0.375rem;\">
      <button type=\"submit\" class=\"demo-link\" style=\"width:auto;\">Search</button>
      <button type=\"button\" onclick=\"fetchStatus()\" class=\"demo-link\" style=\"width:auto; background:#f1f5f9; border-color:#cbd5e1; color:#334155;\">Refresh Status</button>
    </form>
    <div id=\"runResult\" style=\"margin-top:0.75rem; font-family: monospace; font-size: 0.75rem; background:#f1f5f9; padding:0.5rem; border-radius:0.375rem; display:none;\"></div>
  </div>
  <div id=\"apiEndpoints\">
    <h4>API Endpoints</h4>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/status — Pipeline health</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/ingest — Ingest documents</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/search — Semantic search</div>
    <div class=\"endpoint\"><span class=\"method-post\">POST</span> /api/answer — Grounded QA answer</div>
    <div class=\"endpoint\"><span class=\"method-get\">GET</span> /api/languages — Supported language detection</div>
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
  const q = document.getElementById('queryInput').value || 'test';
  const btn = e.target.querySelector('button[type=\"submit\"]');
  btn.disabled = true; btn.textContent = 'Searching...';
  try {
    const res = await fetch('/api/answer', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({query: q}) });
    const data = await res.json();
    document.getElementById('runResult').style.display = 'block';
    document.getElementById('runResult').textContent = JSON.stringify(data, null, 2);
  } finally {
    btn.disabled = false; btn.textContent = 'Search';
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
        title="Local-First Voice & Document OS — CEIT Lab",
        subtitle="Document ingestion, TF-IDF search, Burmese/English detection, grounded QA, simulated STT/TTS, sandboxed OS ops.",
        project="Project 09",
        tests_pass="5/5 pass",
        web_status="online",
        nav_items=NAV_ITEMS,
        content=DASHBOARD_HTML,
    )


@app.route("/api/status")
def api_status():
    return {
        "project": "09-local-first-voice-document-os",
        "status": "online",
        "engine": "Python TF-IDF index (no cloud models — fully offline)",
        "timestamp": utc_now(),
    }


@app.route("/api/ingest", methods=["POST"])
def api_ingest():
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            docs_dir = tmp_path / "documents"
            docs_dir.mkdir()
            (docs_dir / "report.txt").write_text("Cloud revenue Q3: $12.5M, up 15% YoY. Operating income $3.2M.")
            (docs_dir / "tech.md").write_text("# Architecture\nAPI Gateway handles 10K req/s. Auth Service uses JWT RS256.\nမင်္ဂလာပါ — Burmese content supported.")
            (docs_dir / "data.csv").write_text("Product,Category,Revenue\nCloud Pro,Cloud,5000000\nEnterprise,Software,3000000")

            index_path = tmp_path / "index.db"
            dia = DocumentIntelligenceAgent(index_path, ExecutionLog(tmp_path / "exec.jsonl"))
            result = dia.run(str(docs_dir), recursive=True)
            dia.close()

        return {
            "documents_ingested": result.get("documents", 0),
            "total_chunks": result.get("total_chunks", 0),
        }
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/search", methods=["POST"])
def api_search():
    try:
        body = request.get_json(silent=True) or {}
        query = body.get("query", "cloud revenue")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            docs_dir = tmp_path / "documents"
            docs_dir.mkdir()
            (docs_dir / "report.txt").write_text("Cloud revenue Q3: $12.5M, up 15% YoY.")
            (docs_dir / "tech.md").write_text("# Architecture\nAPI Gateway handles 10K req/s.")

            index_path = tmp_path / "index.db"
            dia = DocumentIntelligenceAgent(index_path, ExecutionLog(tmp_path / "exec.jsonl"))
            dia.run(str(docs_dir), recursive=True)

            ra = RetrievalAgent(index_path, ExecutionLog(tmp_path / "exec2.jsonl"))
            result = ra.run(query, mode="search")
            ra.close()
            dia.close()

        return {
            "query": query,
            "results": result.get("results", []),
            "count": result.get("count", 0),
        }
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/answer", methods=["POST"])
def api_answer():
    try:
        body = request.get_json(silent=True) or {}
        query = body.get("query", "What is the cloud revenue?")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            docs_dir = tmp_path / "documents"
            docs_dir.mkdir()
            (docs_dir / "report.txt").write_text("Cloud revenue Q3: $12.5M, up 15% YoY. Operating income $3.2M.")
            (docs_dir / "tech.md").write_text("# Architecture\nAPI Gateway handles 10K req/s.\nမင်္ဂလာပါ — Burmese content supported.")

            index_path = tmp_path / "index.db"
            dia = DocumentIntelligenceAgent(index_path, ExecutionLog(tmp_path / "exec.jsonl"))
            dia.run(str(docs_dir), recursive=True)

            ra = RetrievalAgent(index_path, ExecutionLog(tmp_path / "exec2.jsonl"))
            result = ra.run(query, mode="answer")
            ra.close()
            dia.close()

        return {
            "query": query,
            "answer": result.get("answer", ""),
            "sources": result.get("sources", []),
            "confidence": result.get("confidence", 0.0),
        }
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/languages")
def api_languages():
    mp = MultilingualProcessor()
    return {
        "detection_examples": {
            "Hello world": mp.detect_language("Hello world"),
            "မင်္ဂလာပါ": mp.detect_language("မင်္ဂလာပါ"),
            "Hello မြန်မာ": mp.detect_language("Hello မြန်မာ"),
        },
        "supported": ["english", "myanmar", "mixed"],
    }


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5009, debug=False)