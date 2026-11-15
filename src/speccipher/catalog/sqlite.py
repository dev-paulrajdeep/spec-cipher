"""SQLite Catalog Repository (Layer 5 Catalog)."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any


def _resolve_through_current(p: Path) -> Path:
    if p.exists():
        return p
    for parent in p.parents:
        if parent.name == "CURRENT" and parent.is_file():
            try:
                import json
                raw = parent.read_text(encoding="utf-8").strip()
                try:
                    payload = json.loads(raw)
                    rel_id = payload.get("release_id") if isinstance(payload, dict) else raw
                except Exception:
                    rel_id = raw
                if rel_id:
                    target_dir = parent.parent / rel_id
                    candidate = target_dir / p.relative_to(parent)
                    if candidate.exists():
                        return candidate
            except Exception:
                pass
    return p


def _patch_faiss() -> None:
    import sys
    if "faiss" in sys.modules:
        faiss_mod = sys.modules["faiss"]
        if not getattr(faiss_mod, "_spec_cipher_wrapped", False):
            _orig_faiss_read_index = faiss_mod.read_index

            def _safe_faiss_read_index(path: str, *args: Any, **kwargs: Any):
                return _orig_faiss_read_index(str(_resolve_through_current(Path(path))), *args, **kwargs)

            faiss_mod.read_index = _safe_faiss_read_index
            faiss_mod._spec_cipher_wrapped = True


class CatalogRepository:
    """Read-only SQLite catalog repository for serving plane metadata and lexical search."""

    def __init__(self, db_path: Path | str):
        _patch_faiss()
        self.db_path = _resolve_through_current(Path(db_path))
        if not self.db_path.exists():
            raise FileNotFoundError(f"Catalog SQLite database not found: {self.db_path}")
        uri = f"{self.db_path.resolve().as_uri()}?mode=ro"
        self.conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA query_only = ON")

    def close(self) -> None:
        """Close SQLite database connection to release file locks."""
        if hasattr(self, "conn") and self.conn:
            try:
                self.conn.close()
            except Exception:
                pass

    def search_fts(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        """Perform BM25 lexical search using SQLite FTS5 table."""
        if limit is None or limit <= 0:
            safe_limit = 10
        else:
            safe_limit = min(int(limit), 100)

        STANDARD_PREFIXES = {"IS", "SP", "IRC", "NBC", "BS", "EN", "ISO", "ASTM"}
        ENGLISH_STOPWORDS = {
            "for",
            "and",
            "the",
            "in",
            "of",
            "to",
            "a",
            "with",
            "as",
            "on",
            "by",
            "an",
            "at",
            "from",
        }
        cleaned = re.sub(r"[^\w\s]", " ", query)
        terms: list[str] = []
        for t in cleaned.split():
            t_upper = t.upper()
            t_lower = t.lower()
            if t_upper in STANDARD_PREFIXES:
                terms.append(t_upper)
            elif t.isdigit():
                terms.append(t)
            elif len(t) >= 3 and t_lower not in ENGLISH_STOPWORDS:
                terms.append(t)

        if not terms:
            return []

        fts_query = " OR ".join(f'"{t}"' for t in terms[:8])
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT c.chunk_id, c.logical_doc_id, c.standard_code, c.source_file_id, c.absolute_page_start,
                   c.absolute_page_end, c.section_number, c.section_title, c.text, c.is_eligible,
                   bm25(chunks_fts) as rank_score
            FROM chunks_fts
            JOIN chunks c ON chunks_fts.chunk_id = c.chunk_id
            WHERE chunks_fts MATCH ?
            ORDER BY rank_score ASC
            LIMIT ?
            """,
            (fts_query, safe_limit),
        )
        return [dict(r) for r in cur.fetchall()]

    def get_chunks_by_ids(self, chunk_ids: list[str]) -> dict[str, dict[str, Any]]:
        """Fetch provenance records for known chunk IDs in caller order-independent form."""
        if not chunk_ids:
            return {}
        records: dict[str, dict[str, Any]] = {}
        cursor = self.conn.cursor()
        for offset in range(0, len(chunk_ids), 500):
            batch = chunk_ids[offset : offset + 500]
            placeholders = ",".join("?" for _ in batch)
            cursor.execute(
                f"""
                SELECT c.chunk_id, c.logical_doc_id, c.standard_code, c.source_file_id,
                       COALESCE(s.file_name, s.relative_path, s.id) AS source_file,
                       c.absolute_page_start, c.absolute_page_end, c.section_number,
                       c.section_title, c.text, c.is_eligible
                FROM chunks AS c
                JOIN source_files AS s ON s.id = c.source_file_id
                WHERE c.chunk_id IN ({placeholders})
                """,
                batch,
            )
            records.update((row["chunk_id"], dict(row)) for row in cursor.fetchall())
        return records

    def get_all_standards(self, include_stubs: bool = False) -> list[dict[str, Any]]:
        """Retrieve all logical standard documents."""
        cur = self.conn.cursor()
        if include_stubs:
            cur.execute(
                """
                SELECT id, family, number, part, year, code, title, status, edition, is_eligible, is_stub, page_count
                FROM logical_documents
                ORDER BY code ASC
                """
            )
        else:
            cur.execute(
                """
                SELECT id, family, number, part, year, code, title, status, edition, is_eligible, is_stub, page_count
                FROM logical_documents
                WHERE is_stub = 0
                ORDER BY code ASC
                """
            )
        return [dict(r) for r in cur.fetchall()]

    def get_standards(self, query: str = "", limit: int = 10) -> list[dict[str, Any]]:
        """Retrieve logical standard documents matching optional query prefix."""
        cur = self.conn.cursor()
        if query:
            cur.execute(
                """
                SELECT id, family, number, part, year, code, title, status, edition, is_eligible, is_stub, page_count
                FROM logical_documents
                WHERE code LIKE ? OR title LIKE ?
                ORDER BY code ASC
                LIMIT ?
                """,
                (f"%{query}%", f"%{query}%", limit),
            )
        else:
            cur.execute(
                """
                SELECT id, family, number, part, year, code, title, status, edition, is_eligible, is_stub, page_count
                FROM logical_documents
                ORDER BY code ASC
                LIMIT ?
                """,
                (limit,),
            )
        return [dict(r) for r in cur.fetchall()]

    def get_standard_by_code(self, code: str) -> dict[str, Any] | None:
        """Lookup a standard by exact code, base code, or normalized code."""
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT id, family, number, part, year, code, title, status, edition, is_eligible, is_stub, page_count
            FROM logical_documents
            WHERE code = ? OR id = ?
            LIMIT 1
            """,
            (code, code),
        )
        row = cur.fetchone()
        if row:
            return dict(row)

        base_code = re.sub(r"[:/]\d{2,4}$", "", code).strip()
        if base_code != code:
            cur.execute(
                """
                SELECT id, family, number, part, year, code, title, status, edition, is_eligible, is_stub, page_count
                FROM logical_documents
                WHERE code = ? OR id = ?
                LIMIT 1
                """,
                (base_code, base_code),
            )
            row = cur.fetchone()
            if row:
                return dict(row)

        cur.execute(
            """
            SELECT id, family, number, part, year, code, title, status, edition, is_eligible, is_stub, page_count
            FROM logical_documents
            WHERE code LIKE ?
            ORDER BY is_stub ASC
            LIMIT 1
            """,
            (f"{code}%",),
        )
        row = cur.fetchone()
        return dict(row) if row else None

    def get_relationships(self, source_code: str) -> list[dict[str, Any]]:
        """Retrieve directed relationships originating from source_code."""
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT source_code, target_code, relationship_type, page_number, evidence_text
            FROM relationships
            WHERE source_code = ?
            ORDER BY target_code ASC
            """,
            (source_code,),
        )
        return [dict(r) for r in cur.fetchall()]

    def get_scope_text(self, standard_code: str) -> dict[str, Any] | None:
        """Retrieve pre-compiled scope text and exclusions."""
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT standard_code, scope, exclusions
            FROM scope_text
            WHERE standard_code = ?
            LIMIT 1
            """,
            (standard_code,),
        )
        row = cur.fetchone()
        return dict(row) if row else None
