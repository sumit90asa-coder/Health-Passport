"""Idempotent page-level document chunker reusing health-passport-rag's _split_text logic."""

import sys
from pathlib import Path

from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.document_page import DocumentPage
from app.models.extracted_fact import ExtractedFact
from app.models.retrieval import DocumentChunk

# Reuse _split_text directly from the existing health-passport-rag package if present.
_RAG_ROOT = Path(__file__).resolve().parents[4] / "health-passport-rag"
if _RAG_ROOT.exists() and str(_RAG_ROOT) not in sys.path:
    sys.path.insert(0, str(_RAG_ROOT))

try:
    from rag_core.chunker import _split_text  # type: ignore[import-not-found]
except Exception:
    def _split_text(text: str, size: int = 900, overlap: int = 150) -> list[str]:
        clean = "\n".join(line.strip() for line in text.splitlines() if line.strip())
        if not clean:
            return []
        if len(clean) <= size:
            return [clean]
        chunks: list[str] = []
        start = 0
        while start < len(clean):
            end = min(len(clean), start + size)
            if end < len(clean):
                split_at = max(clean.rfind("\n", start, end), clean.rfind(" ", start, end))
                if split_at > start + size // 2:
                    end = split_at
            piece = clean[start:end].strip()
            if piece:
                chunks.append(piece)
            if end >= len(clean):
                break
            start = max(end - overlap, start + 1)
        return chunks


def index_document_chunks(db: Session, doc: Document) -> int:
    """Idempotently rebuild document_chunks for a document using extracted pages and facts."""
    db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
    db.flush()

    if doc.processing_status == "failed":
        db.commit()
        return 0

    pages = (
        db.query(DocumentPage)
        .filter(DocumentPage.document_id == doc.id)
        .order_by(DocumentPage.page_number)
        .all()
    )
    facts = (
        db.query(ExtractedFact)
        .filter(ExtractedFact.document_id == doc.id, ExtractedFact.patient_id == doc.patient_id)
        .all()
    )

    chunk_idx = 0
    pages_with_text: set[int] = set()
    for page in pages:
        for piece in _split_text(page.extracted_text):
            pages_with_text.add(page.page_number)
            db.add(
                DocumentChunk(
                    document_id=doc.id,
                    patient_id=doc.patient_id,
                    source_page_id=page.id,
                    page_number=page.page_number,
                    chunk_index=chunk_idx,
                    chunk_text=piece,
                    extraction_status=page.processing_status,
                )
            )
            chunk_idx += 1

    # Mirror health-passport-rag: add a compact facts chunk for pages whose OCR text was sparse/empty.
    facts_by_page: dict[uuid.UUID, tuple[int, list[str]]] = {}
    page_num_by_id = {p.id: p.page_number for p in pages}
    for f in facts:
        if f.field_name == "handwritten_region_review":
            continue
        val = f.corrected_value or f.extracted_value or f.original_wording
        if val and f.page_id in page_num_by_id:
            pnum = page_num_by_id[f.page_id]
            if pnum not in pages_with_text:
                facts_by_page.setdefault(f.page_id, (pnum, []))[1].append(f"{f.field_name}: {val}")

    for page_id, (pnum, items) in facts_by_page.items():
        db.add(
            DocumentChunk(
                document_id=doc.id,
                patient_id=doc.patient_id,
                source_page_id=page_id,
                page_number=pnum,
                chunk_index=chunk_idx,
                chunk_text="; ".join(items),
                extraction_status="structured_facts",
            )
        )
        chunk_idx += 1

    db.commit()
    return chunk_idx
