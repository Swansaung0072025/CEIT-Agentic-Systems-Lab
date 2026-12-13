"""Agents for Project 09 — Speech Processing, Document Intelligence, Retrieval,
Workflow Planning, OS Interaction.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared.agent_runtime import BaseAgent, ToolResult  # noqa: E402

# Import here to avoid circular imports
from document_processor import LocalVectorIndex  # noqa: E402


class SpeechProcessingAgent(BaseAgent):
    """Simulated local speech-to-text and text-to-speech."""

    def __init__(self, log):
        super().__init__("speech-processing", "SpeechProcessingAgent", log)
        self.register("transcribe", self._tool_transcribe)
        self.register("synthesize", self._tool_synthesize)

    def _tool_transcribe(self, audio_path: str, language: str = "auto") -> dict:
        # Simulated transcription (no actual audio processing on this host)
        return {
            "text": f"[Simulated transcription of {audio_path}]",
            "language": language,
            "confidence": 0.95,
            "note": "Local STT engine (e.g., whisper.cpp) not available — simulation",
        }

    def _tool_synthesize(self, text: str, language: str = "en", output_path: str = "") -> dict:
        return {
            "audio_path": output_path or "/tmp/speech.wav",
            "duration": len(text) * 0.05,
            "note": "Local TTS engine (e.g., piper) not available — simulation",
        }

    def run(self, audio_path: str = "", text: str = "") -> dict[str, Any]:
        if audio_path:
            return self.call_tool("transcribe", audio_path=audio_path).data or {}
        if text:
            return self.call_tool("synthesize", text=text).data or {}
        return {}


class DocumentIntelligenceAgent(BaseAgent):
    """Document ingestion, chunking, and indexing."""

    def __init__(self, index_path: Path, log):
        super().__init__("document-intelligence", "DocumentIntelligenceAgent", log)
        self.index_path = index_path
        self._index = LocalVectorIndex(index_path)
        self.register("ingest", self._tool_ingest)
        self.register("ingest_dir", self._tool_ingest_dir)

    def _tool_ingest(self, file_path: str) -> dict:
        from document_processor import DocumentIngestion  # noqa: E402

        ingester = DocumentIngestion()
        doc = ingester.ingest_file(Path(file_path))
        self._index.add_document(doc)
        return {
            "doc_id": doc.id,
            "chunks": len(doc.chunks),
            "path": doc.path,
        }

    def _tool_ingest_dir(self, dir_path: str, recursive: bool = True) -> dict:
        from document_processor import DocumentIngestion  # noqa: E402

        ingester = DocumentIngestion()
        docs = ingester.ingest_directory(Path(dir_path), recursive)
        for doc in docs:
            self._index.add_document(doc)
        return {
            "documents": len(docs),
            "total_chunks": sum(len(d.chunks) for d in docs),
        }

    def close(self) -> None:
        """Close the underlying index."""
        self._index.close()

    def run(self, path: str, recursive: bool = True) -> dict[str, Any]:
        if Path(path).is_dir():
            return self.call_tool("ingest_dir", dir_path=path, recursive=recursive).data or {}
        else:
            return self.call_tool("ingest", file_path=path).data or {}


class RetrievalAgent(BaseAgent):
    """Local semantic search and source-grounded responses."""

    def __init__(self, index_path: Path, log):
        super().__init__("retrieval", "RetrievalAgent", log)
        self.index_path = index_path
        self._index = LocalVectorIndex(index_path)
        self.register("search", self._tool_search)
        self.register("answer", self._tool_answer)

    def _tool_search(self, query: str, top_k: int = 5) -> dict:
        from document_processor import MultilingualProcessor  # noqa: E402

        norm_query = MultilingualProcessor.normalize_query(query)
        results = self._index.search(norm_query, top_k)
        return {
            "query": query,
            "results": results,
            "count": len(results),
        }

    def _tool_answer(self, query: str, top_k: int = 3) -> dict:
        search_result = self.call_tool("search", query=query, top_k=top_k).data or {}
        results = search_result.get("results", [])

        # Build grounded answer
        if not results:
            return {
                "answer": "No relevant documents found.",
                "sources": [],
                "confidence": 0.0,
            }

        context = "\n\n".join(f"[{r['source']}] {r['text'][:300]}" for r in results)
        answer = f"Based on the indexed documents:\n\n{context}\n\n[Generated from {len(results)} source(s)]"

        return {
            "answer": answer,
            "sources": [{"source": r["source"], "score": r["score"]} for r in results],
            "confidence": min(0.9, max(r["score"] for r in results)) if results else 0.0,
        }

    def close(self) -> None:
        """Close the underlying index."""
        self._index.close()

    def run(self, query: str, mode: str = "answer") -> dict[str, Any]:
        if mode == "search":
            return self.call_tool("search", query=query).data or {}
        return self.call_tool("answer", query=query).data or {}


class WorkflowPlanningAgent(BaseAgent):
    """Plan multi-step document and file-management workflows."""

    def __init__(self, log):
        super().__init__("workflow-planning", "WorkflowPlanningAgent", log)
        self.register("plan", self._tool_plan)

    def _tool_plan(self, goal: str, available_actions: list[str]) -> dict:
        # Simple planner: break goal into steps based on available actions
        steps = []
        goal_lower = goal.lower()

        if "search" in goal_lower or "find" in goal_lower:
            steps.append({"action": "search", "params": {"query": goal}})
        if "summarize" in goal_lower or "summary" in goal_lower:
            steps.append({"action": "summarize", "params": {}})
        if "organize" in goal_lower or "move" in goal_lower:
            steps.append({"action": "organize_files", "params": {}})
        if "extract" in goal_lower:
            steps.append({"action": "extract_info", "params": {}})

        if not steps:
            steps.append({"action": "search", "params": {"query": goal}})

        return {
            "goal": goal,
            "steps": steps,
            "estimated_steps": len(steps),
        }

    def run(self, goal: str) -> dict[str, Any]:
        return self.call_tool("plan", goal=goal, available_actions=["search", "summarize", "organize", "extract"]).data or {}


class OSInteractionAgent(BaseAgent):
    """Safe local OS interactions with preview/confirmation."""

    def __init__(self, log, sandbox_root: Path):
        super().__init__("os-interaction", "OSInteractionAgent", log)
        self.sandbox_root = sandbox_root
        self.register("list_files", self._tool_list)
        self.register("read_file", self._tool_read)
        self.register("write_file", self._tool_write)
        self.register("move_file", self._tool_move)
        self.register("create_dir", self._tool_mkdir)

    def _resolve(self, path: str) -> Path:
        p = Path(path)
        # On Windows, Unix-style absolute paths (starting with /) are not recognized as absolute
        # Treat them as absolute for sandbox checking
        is_absolute = p.is_absolute() or (os.name == 'nt' and path.startswith('/'))
        if not is_absolute:
            p = self.sandbox_root / p
        # Ensure within sandbox
        try:
            p.resolve().relative_to(self.sandbox_root.resolve())
        except ValueError:
            raise PermissionError(f"Path {path} outside sandbox")
        return p

    def _tool_list(self, path: str = ".") -> dict:
        p = self._resolve(path)
        if not p.exists():
            return {"error": "Not found"}
        items = []
        for item in p.iterdir():
            items.append({
                "name": item.name,
                "type": "dir" if item.is_dir() else "file",
                "size": item.stat().st_size if item.is_file() else 0,
            })
        return {"path": str(p), "items": items}

    def _tool_read(self, path: str) -> dict:
        p = self._resolve(path)
        if not p.exists() or not p.is_file():
            return {"error": "Not a file"}
        content = p.read_text(encoding="utf-8", errors="replace")
        return {"path": str(p), "content": content[:5000]}

    def _tool_write(self, path: str, content: str, confirm: bool = False) -> dict:
        if not confirm:
            return {"error": "Write requires confirm=True"}
        p = self._resolve(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return {"path": str(p), "written": len(content)}

    def _tool_move(self, src: str, dst: str, confirm: bool = False) -> dict:
        if not confirm:
            return {"error": "Move requires confirm=True"}
        src_p = self._resolve(src)
        dst_p = self._resolve(dst)
        dst_p.parent.mkdir(parents=True, exist_ok=True)
        src_p.rename(dst_p)
        return {"moved": str(src_p), "to": str(dst_p)}

    def _tool_mkdir(self, path: str) -> dict:
        p = self._resolve(path)
        p.mkdir(parents=True, exist_ok=True)
        return {"created": str(p)}

    def run(self, action: str, **kwargs) -> dict[str, Any]:
        return self.call_tool(action, **kwargs).data or {}