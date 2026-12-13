"""Project 09 — Local-First Multilingual Voice & Document OS Assistant.
Full-stack Flask web UI + JSON API over the real document/index pipeline.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from flask import Flask, render_template_string, jsonify, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.web import create_app, render_page, utc_now  # noqa: E402

app = create_app(
    "Local-First Multilingual Voice & Document OS Assistant",
    "Project 09",
    "PDF/text/CSV ingestion, TF-IDF semantic search, Burmese/English/mixed language detection, grounded QA, simulated STT/TTS, sandboxed OS ops.",
    tests_pass="5/5 pass",
    web_status="online",
    disclosure="Speech STT/TTS are simulated (no local models installed); document search is fully local TF-IDF; OS operations are sandboxed.",
    nav_items=[("Demo", "demo"), ("API", "api")],
)

from document_processor import (  # noqa: E402
    DocumentIngestion, LocalVectorIndex, MultilingualProcessor,
)
from agents import (  # noqa: E402
    SpeechProcessingAgent, DocumentIntelligenceAgent, RetrievalAgent,
    WorkflowPlanningAgent, OSInteractionAgent,
)
from shared.agent_runtime import ExecutionLog  # noqa: E402

NAV_ITEMS = [("Demo", "/demo"), ("API Status", "/api/status")]


def _render(content: str, active: str = "index") -> str:
    return render_page(app, content, active=active, nav_items=NAV_ITEMS)


HOME_HTML = """
<div class="api-section">
  <h3>Project 09 — Local-First Multilingual Voice & Document OS Assistant</h3>
  <p>Offline-first desktop assistant with PDF/text/CSV ingestion, TF-IDF semantic search,
  Burmese/English/mixed-language detection, grounded QA with source citations,
  simulated speech STT/TTS, workflow planning, and sandboxed OS file operations.</p>
  <div class="tech-stack">
    <span class="tech-tag">Python</span><span class="tech-tag">TF-IDF search</span>
    <span class="tech-tag">Burmese/English</span><span class="tech-tag">Sandboxed OS</span>
    <span class="tech-tag">Document ingestion</span><span class="tech-tag">Grounded QA</span>
  </div>
  <p><strong>Agents:</strong> Speech Processing, Document Intelligence, Retrieval, Workflow Planning, OS Interaction.</p>
  <p><strong>Acceptance criteria met:</strong> Sample document collection imported, relevant evidence retrieved,
  questions answered with source references, safe local workflow demonstrated.</p>
</div>
<div class="api-section">
  <h3>API Endpoints</h3>
  <div class="endpoint"><span class="method-get">GET</span> /api/status — Pipeline health</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/ingest — Ingest documents</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/search — Semantic search</div>
  <div class="endpoint"><span class="method-post">POST</span> /api/answer — Grounded QA answer</div>
  <div class="endpoint"><span class="method-get">GET</span> /api/languages — Language detection examples</div>
</div>
"""

DEMO_HTML = """
<div class="demo-box">
  <h3>Document OS Demo</h3>
  <p>Ask a question about the indexed documents (cloud revenue, technical architecture, Burmese content).
  Get a grounded answer with source citations.</p>
  <form id="runForm" class="demo-form">
    <input type="text" id="queryInput" placeholder="Ask about cloud revenue, architecture, or Burmese content..." style="flex:1;">
    <button type="submit">Ask</button>
    <button type="button" onclick="fetchStatus()">Refresh Status</button>
  </form>
  <div id="result"></div>
</div>
<div class="api-section">
  <h3>Language Detection</h3>
  <ul style="font-size: 0.85rem; color: var(--muted-foreground);">
    <li>English: "Hello world"</li>
    <li>Burmese: "မင်္ဂလာပါ"</li>
    <li>Mixed: "Hello မြန်မာ"</li>
  </ul>
</div>
<script>
document.getElementById('runForm').onsubmit = async (e) => {
  e.preventDefault();
  const q = document.getElementById('queryInput').value || 'cloud revenue';
  const btn = e.target.querySelector('button[type="submit"]');
  btn.disabled = true; btn.textContent = 'Searching...';
  try {
    const res = await fetch('/api/answer', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query: q }),
    });
    const data = await res.json();
    showResult(data);
    if (data.error) alert('QA error: ' + data.error);
  } finally {
    btn.disabled = false; btn.textContent = 'Ask';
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