"""Document ingestion and local semantic search for Project 09.

Supports PDF, text, and spreadsheet ingestion with local vector search.
No cloud dependencies — fully offline operation.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class Document:
    id: str
    path: str
    content: str
    metadata: dict[str, Any]
    chunks: list[str]


class DocumentIngestion:
    """Ingest and chunk documents for indexing."""

    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 50):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def ingest_file(self, path: Path) -> Document:
        """Ingest a single file."""
        ext = path.suffix.lower()

        if ext == ".txt" or ext == ".md":
            content = path.read_text(encoding="utf-8", errors="replace")
        elif ext == ".pdf":
            content = self._extract_pdf(path)
        elif ext in (".csv", ".xlsx", ".xls"):
            content = self._extract_spreadsheet(path)
        else:
            content = f"[Unsupported file type: {ext}]"

        chunks = self._chunk_text(content)
        doc_id = hashlib.sha256(path.read_bytes()).hexdigest()[:16]

        return Document(
            id=doc_id,
            path=str(path),
            content=content,
            metadata={"size": path.stat().st_size, "ext": ext},
            chunks=chunks,
        )

    def _extract_pdf(self, path: Path) -> str:
        """Extract text from PDF using pure Python (simplified)."""
        # In production, would use pypdf or pdfplumber
        # Here we simulate with a placeholder
        return f"[PDF content from {path.name}]"

    def _extract_spreadsheet(self, path: Path) -> str:
        """Extract text from spreadsheet."""
        if path.suffix.lower() == ".csv":
            return path.read_text(encoding="utf-8", errors="replace")
        return f"[Spreadsheet content from {path.name}]"

    def _chunk_text(self, text: str) -> list[str]:
        """Split text into overlapping chunks."""
        words = text.split()
        if len(words) <= self.chunk_size:
            return [text]

        chunks = []
        for i in range(0, len(words), self.chunk_size - self.chunk_overlap):
            chunk = " ".join(words[i:i + self.chunk_size])
            chunks.append(chunk)
        return chunks

    def ingest_directory(self, dir_path: Path, recursive: bool = True) -> list[Document]:
        """Ingest all supported files in a directory."""
        docs = []
        pattern = "**/*" if recursive else "*"
        for ext in (".txt", ".md", ".pdf", ".csv", ".xlsx", ".xls"):
            for file in dir_path.glob(f"{pattern}{ext}"):
                if file.is_file():
                    try:
                        docs.append(self.ingest_file(file))
                    except Exception as e:
                        print(f"Failed to ingest {file}: {e}")
        return docs


class LocalVectorIndex:
    """Simple local vector index using TF-IDF-like scoring (no external deps)."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        # Use in-memory database for testing if path is special
        if str(db_path) == ":memory:":
            self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        else:
            self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._init_db()

    def _init_db(self) -> None:
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                path TEXT,
                content TEXT,
                metadata TEXT
            )
        """)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS chunks (
                id TEXT PRIMARY KEY,
                doc_id TEXT,
                chunk_index INTEGER,
                text TEXT,
                FOREIGN KEY(doc_id) REFERENCES documents(id)
            )
        """)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS terms (
                term TEXT,
                chunk_id TEXT,
                tf REAL,
                FOREIGN KEY(chunk_id) REFERENCES chunks(id),
                PRIMARY KEY(term, chunk_id)
            )
        """)
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_terms_term ON terms(term)")
        self._conn.commit()

    def close(self) -> None:
        """Close the database connection."""
        if hasattr(self, '_conn') and self._conn:
            self._conn.close()
            self._conn = None

    def __del__(self):
        self.close()

    def _tokenize(self, text: str) -> list[str]:
        return re.findall(r'\b\w+\b', text.lower())

    def add_document(self, doc: Document) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO documents VALUES (?, ?, ?, ?)",
            (doc.id, doc.path, doc.content, json.dumps(doc.metadata))
        )
        for i, chunk in enumerate(doc.chunks):
            chunk_id = f"{doc.id}_{i}"
            self._conn.execute(
                "INSERT OR REPLACE INTO chunks VALUES (?, ?, ?, ?)",
                (chunk_id, doc.id, i, chunk)
            )
            # Compute TF for terms
            terms = self._tokenize(chunk)
            term_counts = {}
            for t in terms:
                term_counts[t] = term_counts.get(t, 0) + 1
            for term, count in term_counts.items():
                tf = count / len(terms) if terms else 0
                self._conn.execute(
                    "INSERT OR REPLACE INTO terms VALUES (?, ?, ?)",
                    (term, chunk_id, tf)
                )
        self._conn.commit()

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        """Search for relevant chunks using TF-IDF scoring."""
        query_terms = self._tokenize(query)
        if not query_terms:
            return []

        # Get document frequency for IDF
        total_chunks_row = self._conn.execute("SELECT COUNT(*) FROM chunks").fetchone()
        total_chunks = total_chunks_row[0] if total_chunks_row else 0

        scores: dict[str, float] = {}
        for term in query_terms:
            df_row = self._conn.execute(
                "SELECT COUNT(DISTINCT chunk_id) FROM terms WHERE term = ?", (term,)
            ).fetchone()
            df = df_row[0] if df_row else 0
            idf = 0.0 if df == 0 else (total_chunks / df) if df else 0.0

            rows = self._conn.execute(
                "SELECT chunk_id, tf FROM terms WHERE term = ?", (term,)
            ).fetchall()
            for chunk_id, tf in rows:
                scores[chunk_id] = scores.get(chunk_id, 0.0) + tf * idf

        # Get top-k chunks
        sorted_chunks = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_k]

        results = []
        for chunk_id, score in sorted_chunks:
            row = self._conn.execute(
                "SELECT c.text, c.doc_id, c.chunk_index, d.path FROM chunks c JOIN documents d ON c.doc_id = d.id WHERE c.id = ?",
                (chunk_id,)
            ).fetchone()
            if row:
                results.append({
                    "chunk_id": chunk_id,
                    "text": row[0],
                    "doc_id": row[1],
                    "chunk_index": row[2],
                    "source": row[3],
                    "score": score,
                })
        return results

    def get_document(self, doc_id: str) -> Document | None:
        row = self._conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            return None
        chunks = self._conn.execute(
            "SELECT text FROM chunks WHERE doc_id = ? ORDER BY chunk_index", (doc_id,)
        ).fetchall()
        return Document(
            id=row[0],
            path=row[1],
            content=row[2],
            metadata=json.loads(row[3]),
            chunks=[c[0] for c in chunks],
        )


class MultilingualProcessor:
    """Handle Burmese and English text processing."""

    BURMESE_RANGE = (0x1000, 0x109F)  # Myanmar block

    @staticmethod
    def detect_language(text: str) -> str:
        """Detect if text is primarily Burmese, English, or mixed."""
        myanmar_chars = sum(1 for c in text if MultilingualProcessor.BURMESE_RANGE[0] <= ord(c) <= MultilingualProcessor.BURMESE_RANGE[1])
        ascii_chars = sum(1 for c in text if ord(c) < 128 and c.isalnum())
        total = myanmar_chars + ascii_chars
        if total == 0:
            return "unknown"
        if myanmar_chars / total > 0.5:
            return "myanmar"
        if ascii_chars / total > 0.5:
            return "english"
        return "mixed"

    @staticmethod
    def normalize_query(query: str) -> str:
        """Normalize mixed-language query for search."""
        # In production, would use proper tokenization for each language
        return query.strip().lower()