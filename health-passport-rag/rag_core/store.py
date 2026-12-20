import json
import re
import sqlite3
import threading
from datetime import datetime, timezone
import numpy as np

from rag_core.schemas import AccessScope, IngestDocumentRequest

# Expand common patient lay terms so FTS5 catches clinical records even before semantic ranking
LAY_SYNONYMS: dict[str, list[str]] = {
    "sugar": ["diabetes", "glucose", "hba1c", "metformin", "insulin", "glimepiride"],
    "bp": ["blood pressure", "hypertension", "amlodipine", "telmisartan", "losartan"],
    "pressure": ["blood pressure", "hypertension"],
    "allergy": ["allergic", "allergy", "hypersensitivity", "reaction", "rash"],
    "allergies": ["allergic", "allergy", "hypersensitivity", "reaction"],
    "breathing": ["asthma", "copd", "dyspnea", "inhaler", "salbutamol", "budesonide"],
    "heart": ["cardiac", "ecg", "echo", "aspirin", "atorvastatin", "chest pain"],
    "kidney": ["renal", "creatinine", "urea", "egfr"],
    "liver": ["hepatic", "sgpt", "sgot", "alt", "ast", "bilirubin"],
    "thyroid": ["tsh", "t3", "t4", "thyroxine", "levothyroxine"],
}


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[A-Za-z0-9_]+", text.lower())
    expanded: list[str] = []
    for t in tokens:
        if len(t) >= 2 and t not in expanded:
            expanded.append(t)
        for syn in LAY_SYNONYMS.get(t, []):
            for sub in syn.split():
                if sub not in expanded:
                    expanded.append(sub)
    return expanded[:24]


class RagStore:
    """SQLite + FTS5 + vector store scoped strictly by patient_id and AccessScope.

    shortcut: SQLite + FTS5 + in-process numpy cosine over patient scope for zero-setup
    team sharing; swap to Postgres pgvector when exceeding ~50k chunks.
    """

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._conn.execute("PRAGMA journal_mode = WAL;")
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS rag_documents (
                    document_id TEXT PRIMARY KEY,
                    patient_id TEXT NOT NULL,
                    original_filename TEXT NOT NULL,
                    document_type TEXT NOT NULL,
                    upload_date TEXT NOT NULL,
                    classification_confidence REAL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_rag_docs_patient
                    ON rag_documents(patient_id, upload_date);

                CREATE TABLE IF NOT EXISTS rag_chunks (
                    chunk_id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL REFERENCES rag_documents(document_id) ON DELETE CASCADE,
                    patient_id TEXT NOT NULL,
                    page_number INTEGER NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    raw_text TEXT NOT NULL,
                    chunk_text TEXT NOT NULL,
                    confidence REAL,
                    extraction_method TEXT NOT NULL,
                    embedding_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_rag_chunks_doc ON rag_chunks(document_id);

                CREATE VIRTUAL TABLE IF NOT EXISTS rag_chunks_fts USING fts5(
                    chunk_id UNINDEXED,
                    document_id UNINDEXED,
                    raw_text
                );

                CREATE TABLE IF NOT EXISTS rag_facts (
                    fact_id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL REFERENCES rag_documents(document_id) ON DELETE CASCADE,
                    patient_id TEXT NOT NULL,
                    page_number INTEGER NOT NULL,
                    field_name TEXT NOT NULL,
                    extracted_value TEXT,
                    original_wording TEXT NOT NULL,
                    supporting_quote TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    verification_status TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_rag_facts_doc ON rag_facts(document_id);
                """
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def upsert_document(
        self, doc: IngestDocumentRequest, chunks: list[dict], embeddings: list[list[float]]
    ) -> tuple[int, int]:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM rag_chunks_fts WHERE document_id = ?", (doc.document_id,))
            self._conn.execute("DELETE FROM rag_documents WHERE document_id = ?", (doc.document_id,))

            self._conn.execute(
                """
                INSERT INTO rag_documents (
                    document_id, patient_id, original_filename, document_type,
                    upload_date, classification_confidence, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc.document_id,
                    doc.patient_id,
                    doc.original_filename,
                    doc.document_type,
                    doc.upload_date,
                    doc.classification_confidence,
                    now,
                ),
            )

            for chunk, emb in zip(chunks, embeddings, strict=True):
                self._conn.execute(
                    """
                    INSERT INTO rag_chunks (
                        chunk_id, document_id, patient_id, page_number, chunk_index,
                        raw_text, chunk_text, confidence, extraction_method, embedding_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        chunk["chunk_id"],
                        doc.document_id,
                        doc.patient_id,
                        chunk["page_number"],
                        chunk["chunk_index"],
                        chunk["raw_text"],
                        chunk["chunk_text"],
                        chunk["confidence"],
                        chunk["extraction_method"],
                        json.dumps(emb),
                    ),
                )
                self._conn.execute(
                    "INSERT INTO rag_chunks_fts (chunk_id, document_id, raw_text) VALUES (?, ?, ?)",
                    (chunk["chunk_id"], doc.document_id, chunk["raw_text"]),
                )

            for idx, fact in enumerate(doc.facts):
                self._conn.execute(
                    """
                    INSERT INTO rag_facts (
                        fact_id, document_id, patient_id, page_number, field_name,
                        extracted_value, original_wording, supporting_quote,
                        confidence, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"{doc.document_id}:f{idx}",
                        doc.document_id,
                        doc.patient_id,
                        fact.page_number,
                        fact.field_name,
                        fact.extracted_value,
                        fact.original_wording,
                        fact.supporting_quote,
                        fact.confidence,
                        fact.verification_status,
                    ),
                )
        return len(chunks), len(doc.facts)

    def delete_document(self, document_id: str, patient_id: str) -> bool:
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT 1 FROM rag_documents WHERE document_id = ? AND patient_id = ?",
                (document_id, patient_id),
            ).fetchone()
            if not row:
                return False
            self._conn.execute("DELETE FROM rag_chunks_fts WHERE document_id = ?", (document_id,))
            self._conn.execute(
                "DELETE FROM rag_documents WHERE document_id = ? AND patient_id = ?",
                (document_id, patient_id),
            )
            return True

    def _resolve_allowed_docs(self, patient_id: str, scope: AccessScope) -> dict[str, sqlite3.Row]:
        # Fail closed: shared/non-owner queries MUST explicitly list allowed_document_ids
        if not scope.is_owner and scope.allowed_document_ids is None:
            return {}
        if scope.allowed_document_ids is not None and len(scope.allowed_document_ids) == 0:
            return {}

        clauses = ["patient_id = ?"]
        params: list[object] = [patient_id]

        if scope.allowed_document_ids is not None:
            placeholders = ",".join("?" for _ in scope.allowed_document_ids)
            clauses.append(f"document_id IN ({placeholders})")
            params.extend(scope.allowed_document_ids)

        if scope.allowed_document_types:
            placeholders = ",".join("?" for _ in scope.allowed_document_types)
            clauses.append(f"document_type IN ({placeholders})")
            params.extend(scope.allowed_document_types)

        if scope.date_from:
            clauses.append("upload_date >= ?")
            params.append(scope.date_from)
        if scope.date_to:
            clauses.append("upload_date <= ?")
            params.append(scope.date_to)

        sql = f"SELECT * FROM rag_documents WHERE {' AND '.join(clauses)}"
        rows = self._conn.execute(sql, params).fetchall()
        return {r["document_id"]: r for r in rows}

    def search_hybrid(
        self,
        patient_id: str,
        query: str,
        query_embedding: list[float],
        scope: AccessScope,
        top_k: int = 8,
    ) -> list[dict]:
        with self._lock:
            allowed_docs = self._resolve_allowed_docs(patient_id, scope)
            if not allowed_docs:
                return []

            doc_ids = list(allowed_docs.keys())
            placeholders = ",".join("?" for _ in doc_ids)

            chunk_rows = self._conn.execute(
                f"SELECT * FROM rag_chunks WHERE document_id IN ({placeholders})",
                doc_ids,
            ).fetchall()

            # 1. Vector similarity ranking
            vector_ranks: dict[str, int] = {}
            chunk_by_id: dict[str, dict] = {}
            if chunk_rows and query_embedding:
                q_vec = np.asarray(query_embedding, dtype=np.float32)
                q_norm = float(np.linalg.norm(q_vec))
                mat = np.asarray([json.loads(r["embedding_json"]) for r in chunk_rows], dtype=np.float32)
                norms = np.linalg.norm(mat, axis=1)
                denom = np.where((norms * q_norm) == 0, 1.0, norms * q_norm)
                sims = (mat @ q_vec) / denom
                order = np.argsort(-sims)
                for rank, idx in enumerate(order[: top_k * 2], start=1):
                    row = chunk_rows[int(idx)]
                    cid = row["chunk_id"]
                    vector_ranks[cid] = rank
                    doc = allowed_docs[row["document_id"]]
                    chunk_by_id[cid] = {
                        "item_id": cid,
                        "document_id": row["document_id"],
                        "original_filename": doc["original_filename"],
                        "document_type": doc["document_type"],
                        "upload_date": doc["upload_date"],
                        "page_number": row["page_number"],
                        "quote": row["raw_text"],
                        "text_for_llm": row["chunk_text"],
                        "confidence": row["confidence"],
                        "extraction_method": row["extraction_method"],
                    }

            # 2. FTS5 keyword ranking (BM25)
            fts_ranks: dict[str, int] = {}
            tokens = _tokenize(query)
            if tokens:
                fts_expr = " OR ".join(f'"{t}"' for t in tokens)
                fts_rows = self._conn.execute(
                    f"""
                    SELECT f.chunk_id, bm25(rag_chunks_fts) AS rank_score
                    FROM rag_chunks_fts f
                    WHERE f.document_id IN ({placeholders})
                      AND rag_chunks_fts MATCH ?
                    ORDER BY rank_score
                    LIMIT ?
                    """,
                    [*doc_ids, fts_expr, top_k * 2],
                ).fetchall()
                for rank, r in enumerate(fts_rows, start=1):
                    cid = r["chunk_id"]
                    fts_ranks[cid] = rank
                    if cid not in chunk_by_id:
                        row = next((cr for cr in chunk_rows if cr["chunk_id"] == cid), None)
                        if row is not None:
                            doc = allowed_docs[row["document_id"]]
                            chunk_by_id[cid] = {
                                "item_id": cid,
                                "document_id": row["document_id"],
                                "original_filename": doc["original_filename"],
                                "document_type": doc["document_type"],
                                "upload_date": doc["upload_date"],
                                "page_number": row["page_number"],
                                "quote": row["raw_text"],
                                "text_for_llm": row["chunk_text"],
                                "confidence": row["confidence"],
                                "extraction_method": row["extraction_method"],
                            }

            # 3. Structured fact matches
            fact_ranks: dict[str, int] = {}
            if tokens:
                fact_rows = self._conn.execute(
                    f"SELECT * FROM rag_facts WHERE document_id IN ({placeholders})",
                    doc_ids,
                ).fetchall()
                scored_facts: list[tuple[int, sqlite3.Row]] = []
                for fr in fact_rows:
                    haystack = " ".join(
                        filter(
                            None,
                            [fr["field_name"], fr["extracted_value"], fr["original_wording"], fr["supporting_quote"]],
                        )
                    ).lower()
                    hits = sum(1 for t in tokens if t in haystack)
                    if hits > 0:
                        scored_facts.append((hits, fr))
                scored_facts.sort(key=lambda x: (-x[0], -x[1]["confidence"]))
                for rank, (_, fr) in enumerate(scored_facts[:top_k], start=1):
                    fid = fr["fact_id"]
                    fact_ranks[fid] = rank
                    doc = allowed_docs[fr["document_id"]]
                    quote = fr["supporting_quote"] or fr["original_wording"] or (fr["extracted_value"] or "")
                    chunk_by_id[fid] = {
                        "item_id": fid,
                        "document_id": fr["document_id"],
                        "original_filename": doc["original_filename"],
                        "document_type": doc["document_type"],
                        "upload_date": doc["upload_date"],
                        "page_number": fr["page_number"],
                        "quote": quote,
                        "text_for_llm": (
                            f"[Verified Fact | Doc: {doc['original_filename']} | "
                            f"Date: {doc['upload_date']} | Page: {fr['page_number']} | "
                            f"Status: {fr['verification_status']}]\n"
                            f"{fr['field_name']}: {fr['extracted_value'] or fr['original_wording']} "
                            f"(Quote: {quote})"
                        ),
                        "confidence": fr["confidence"],
                        "extraction_method": "extracted_fact",
                    }

        # Reciprocal Rank Fusion (RRF) across the 3 signals
        rrf_scores: dict[str, float] = {}
        for rank_map in (vector_ranks, fts_ranks, fact_ranks):
            for item_id, rank in rank_map.items():
                rrf_scores[item_id] = rrf_scores.get(item_id, 0.0) + 1.0 / (60 + rank)

        ranked_ids = sorted(rrf_scores, key=lambda i: rrf_scores[i], reverse=True)
        return [chunk_by_id[i] for i in ranked_ids[:top_k] if i in chunk_by_id]
