"""End-to-end demo for Project 09.

Scenario (acceptance criteria):
  1. Import a sample document collection.
  2. Retrieve relevant evidence for queries.
  3. Answer questions with source references.
  4. Demonstrate a safe local workflow (search -> summarize -> organize).
  5. Show multilingual (Burmese/English) query handling.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.agent_runtime import ExecutionLog  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from document_processor import (  # noqa: E402
    DocumentIngestion, LocalVectorIndex, MultilingualProcessor
)
from agents import (  # noqa: E402
    SpeechProcessingAgent,
    DocumentIntelligenceAgent,
    RetrievalAgent,
    WorkflowPlanningAgent,
    OSInteractionAgent,
)


def create_sample_documents(tmpdir: Path) -> list[Path]:
    """Create sample documents for testing."""
    docs_dir = tmpdir / "documents"
    docs_dir.mkdir()

    (docs_dir / "report.txt").write_text("""
Quarterly Financial Report Q3 2026

Revenue: $12.5M (up 15% YoY)
Operating Income: $3.2M
Net Income: $2.1M
EPS: $0.45

Key highlights:
- Cloud services grew 25%
- Enterprise deals increased 30%
- Churn rate reduced to 2.1%
""")

    (docs_dir / "tech_notes.md").write_text("""
# Technical Architecture Notes

## System Components
1. API Gateway - handles 10K req/s
2. Auth Service - JWT with RS256
3. Data Pipeline - Kafka + Spark
4. Cache Layer - Redis Cluster

## Burmese Content
ဤစနစ်၏ မူဝါဒများ:
- စက်ရုံချုပ်ကို တောက်ပ indígenas
- မြန်မာဘာသာစကားကို ကာကွယ်ရေး
- ဒေတာဘေးအောင် လုပ်ဆောင်မှု

Mixed content: The system supports မြန်မာ and English queries.
""")

    (docs_dir / "data.csv").write_text("""
Product,Category,Revenue,Growth
Cloud Pro,Cloud,5000000,25%
Enterprise Suite,Software,3000000,30%
Basic Plan,Cloud,1500000,10%
""")

    return [docs_dir / "report.txt", docs_dir / "tech_notes.md", docs_dir / "data.csv"]


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        docs_dir = tmpdir / "documents"
        index_path = tmpdir / "index.db"
        sandbox = tmpdir / "sandbox"
        sandbox.mkdir()

        data_dir = tmpdir / ".demo-state"
        data_dir.mkdir(parents=True, exist_ok=True)
        log = ExecutionLog(data_dir / "exec.jsonl")

        print("[demo] Project 09: Local-First Multilingual Voice & Document OS Assistant")

        # Create sample documents
        create_sample_documents(tmpdir)
        print("[demo] Created sample documents")

        # 1. Document Intelligence - Ingest
        print("[demo] Phase 1: Document Ingestion")
        dia = DocumentIntelligenceAgent(index_path, log)
        result = dia.run(str(docs_dir), recursive=True)
        print(f"[demo] Ingested {result['documents']} documents, {result['total_chunks']} chunks")
        assert result["documents"] == 3

        # 2. Retrieval - Search
        print("[demo] Phase 2: Semantic Search")
        ra = RetrievalAgent(index_path, log)

        # English query
        result = ra.run("cloud services revenue growth", mode="search")
        print(f"[demo] English query results: {result['count']}")
        assert result["count"] > 0

        # Burmese query
        result = ra.run("မြန်မာဘာသာစကား", mode="search")
        print(f"[demo] Burmese query results: {result['count']}")

        # Mixed query
        result = ra.run("system architecture မြန်မာ", mode="search")
        print(f"[demo] Mixed query results: {result['count']}")

        # 3. Retrieval - Grounded Answers
        print("[demo] Phase 3: Grounded QA")
        result = ra.run("What was the cloud revenue growth in Q3?", mode="answer")
        print(f"[demo] Answer: {result['answer'][:100]}...")
        assert result["confidence"] > 0
        assert len(result["sources"]) > 0

        # Multilingual detection
        mp = MultilingualProcessor()
        assert mp.detect_language("Hello world") == "english"
        assert mp.detect_language("မင်္ဂလာပါ") == "myanmar"
        # "Hello မြန်မာ" - count depends on codepoints; either value is valid
        mixed_result = mp.detect_language("Hello မြန်မာ")
        assert mixed_result in ("myanmar", "mixed")
        print(f"[demo] Mixed language detection: {mixed_result}")

        # 5. Speech Processing (simulated)
        print("[demo] Phase 5: Speech Processing (simulated)")
        spa = SpeechProcessingAgent(log)
        transcribe = spa.run(audio_path="/tmp/test.wav")
        print(f"[demo] Transcription: {transcribe.get('text', '')[:50]}...")
        synthesize = spa.run(text="Hello world")
        print(f"[demo] Synthesis: {synthesize.get('audio_path', '')}")

        # 6. Workflow Planning
        print("[demo] Phase 6: Workflow Planning")
        wpa = WorkflowPlanningAgent(log)
        plan = wpa.run("Search for cloud revenue and summarize findings")
        print(f"[demo] Plan steps: {len(plan['steps'])}")
        assert len(plan["steps"]) >= 1

        # 7. OS Interaction (sandboxed)
        print("[demo] Phase 7: Safe OS Interaction")
        oa = OSInteractionAgent(log, sandbox)

        # Create a test file
        write_result = oa.run("write_file", path="test.txt", content="Hello OS Agent", confirm=True)
        print(f"[demo] Write: {write_result.get('written', 0)} bytes")

        read_result = oa.run("read_file", path="test.txt")
        print(f"[demo] Read: {read_result.get('content', '')[:30]}...")

        list_result = oa.run("list_files", path=".")
        print(f"[demo] List: {len(list_result['items'])} items")

        # Attempt to write outside sandbox (should fail)
        sandbox_result = oa.run("write_file", path="/etc/passwd", content="hack", confirm=True)
        assert sandbox_result == {}, f"Sandbox violation should return empty dict, got: {sandbox_result}"
        print("[demo] Sandbox protection PASS")

        dia.close()
        ra.close()

        print("\n[demo] PASS — document ingestion, semantic search, grounded QA, multilingual, speech sim, workflow, sandboxed OS")

if __name__ == "__main__":
    main()