from typing import Protocol
from rag_core.chunker import build_chunks
from rag_core.schemas import (
    Citation,
    IngestDocumentRequest,
    IngestResponse,
    QueryClaim,
    QueryRequest,
    QueryResponse,
)
from rag_core.store import RagStore

RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "answer": {"type": "STRING"},
        "not_found": {"type": "BOOLEAN"},
        "uncertainty_or_conflicts": {"type": "STRING", "nullable": True},
        "claims": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "statement": {"type": "STRING"},
                    "citation_ids": {"type": "ARRAY", "items": {"type": "STRING"}},
                },
                "required": ["statement", "citation_ids"],
            },
        },
    },
    "required": ["answer", "not_found", "claims"],
}

SYSTEM_PROMPT = """You are a medical record retrieval assistant for a Digital Health Passport.
Rules:
1. Answer ONLY using the numbered evidence snippets [S1], [S2], ... provided below. Never use outside medical knowledge to fill gaps or assume conditions/medications not in the snippets.
2. Every factual statement in `claims` must cite valid snippet IDs like ["S1"]. Also cite inline in `answer` using [S1], [S2].
3. If the answer is not present in the snippets, set `not_found` to true and clearly state that no matching record was found in the accessible documents.
4. If any cited snippet has confidence < 0.8 or comes from OCR, or if two documents show conflicting information, explain that clearly in `uncertainty_or_conflicts`.
5. Never provide medical diagnoses or treatment advice; only report what is written in the records."""


class LLMBackend(Protocol):
    async def embed_texts(self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]: ...
    async def generate_json(
        self, system_prompt: str, user_prompt: str, response_schema: dict
    ) -> dict: ...


class RagPipeline:
    def __init__(self, store: RagStore, llm: LLMBackend) -> None:
        self._store = store
        self._llm = llm

    async def ingest(self, doc: IngestDocumentRequest) -> IngestResponse:
        chunks = build_chunks(doc)
        embeddings = await self._llm.embed_texts(
            [c["chunk_text"] for c in chunks], task_type="RETRIEVAL_DOCUMENT"
        )
        chunks_count, facts_count = self._store.upsert_document(doc, chunks, embeddings)
        return IngestResponse(
            document_id=doc.document_id,
            patient_id=doc.patient_id,
            chunks_indexed=chunks_count,
            facts_indexed=facts_count,
        )

    def delete(self, document_id: str, patient_id: str) -> bool:
        return self._store.delete_document(document_id, patient_id)

    async def query(self, req: QueryRequest) -> QueryResponse:
        query_vecs = await self._llm.embed_texts([req.query], task_type="RETRIEVAL_QUERY")
        query_emb = query_vecs[0] if query_vecs else []
        evidence = self._store.search_hybrid(
            patient_id=req.patient_id,
            query=req.query,
            query_embedding=query_emb,
            scope=req.access_scope,
            top_k=req.top_k,
        )
        if not evidence:
            return QueryResponse(
                answer="No matching information was found in the accessible medical records.",
                claims=[],
                citations=[],
                not_found=True,
                uncertainty_or_conflicts=None,
            )

        source_map: dict[str, dict] = {}
        context_lines: list[str] = []
        for idx, item in enumerate(evidence, start=1):
            sid = f"S{idx}"
            source_map[sid] = item
            conf_str = f"{item['confidence']:.2f}" if item["confidence"] is not None else "unknown"
            context_lines.append(
                f"[{sid}] (Doc: {item['original_filename']} | Type: {item['document_type']} | "
                f"Date: {item['upload_date']} | Page: {item['page_number']} | "
                f"Confidence: {conf_str} | Method: {item['extraction_method']})\n{item['text_for_llm']}"
            )

        tone = (
            "Use plain, accessible patient-friendly language and briefly explain complex medical terms."
            if req.mode == "simple"
            else "Use concise clinical language suitable for a reviewing doctor."
        )
        lang_rule = (
            f"Write the answer and uncertainty notes in {req.response_language}, keeping original drug/test names intact."
            if req.response_language
            else "Respond in the same language as the user's question."
        )
        user_prompt = (
            f"Mode: {tone}\nLanguage: {lang_rule}\n\n"
            f"Question: {req.query}\n\nEvidence:\n" + "\n\n".join(context_lines)
        )

        raw = await self._llm.generate_json(SYSTEM_PROMPT, user_prompt, RESPONSE_SCHEMA)
        return self._verify_and_hydrate(raw, source_map)

    @staticmethod
    def _verify_and_hydrate(raw: dict, source_map: dict[str, dict]) -> QueryResponse:
        # Strip any citation IDs not returned by retrieval so hallucinated references cannot pass through
        verified_claims: list[QueryClaim] = []
        used_ids: list[str] = []
        for c in raw.get("claims") or []:
            valid_ids = [sid for sid in c.get("citation_ids", []) if sid in source_map]
            if valid_ids:
                verified_claims.append(QueryClaim(statement=c["statement"], citation_ids=valid_ids))
                for sid in valid_ids:
                    if sid not in used_ids:
                        used_ids.append(sid)

        citations = [
            Citation(
                citation_id=sid,
                document_id=source_map[sid]["document_id"],
                original_filename=source_map[sid]["original_filename"],
                document_type=source_map[sid]["document_type"],
                upload_date=source_map[sid]["upload_date"],
                page_number=source_map[sid]["page_number"],
                quote=source_map[sid]["quote"][:400],
                confidence=source_map[sid]["confidence"],
            )
            for sid in used_ids
        ]

        not_found = bool(raw.get("not_found", False)) or (not citations and not raw.get("answer"))
        return QueryResponse(
            answer=raw.get("answer") or "No matching information was found in the accessible medical records.",
            claims=verified_claims,
            citations=citations,
            not_found=not_found,
            uncertainty_or_conflicts=raw.get("uncertainty_or_conflicts"),
        )
