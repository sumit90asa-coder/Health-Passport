from rag_core.schemas import IngestDocumentRequest

CHUNK_SIZE = 900
CHUNK_OVERLAP = 150


def _split_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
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
            # Prefer breaking on newline or space so medical terms aren't cut in half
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


def build_chunks(doc: IngestDocumentRequest) -> list[dict]:
    """Create page-preserving chunks prefixed with document metadata for retrieval."""
    chunks: list[dict] = []
    base_conf = doc.classification_confidence
    header_base = (
        f"[Document: {doc.original_filename} | Type: {doc.document_type} | Date: {doc.upload_date}"
    )

    for page in doc.pages:
        for idx, raw_piece in enumerate(_split_text(page.extracted_text)):
            # OCR pages carry slightly higher uncertainty when no explicit confidence is supplied
            conf = base_conf if base_conf is not None else (0.75 if "ocr" in page.extraction_method.lower() else 0.95)
            chunks.append(
                {
                    "chunk_id": f"{doc.document_id}:p{page.page_number}:c{idx}",
                    "document_id": doc.document_id,
                    "patient_id": doc.patient_id,
                    "page_number": page.page_number,
                    "chunk_index": idx,
                    "raw_text": raw_piece,
                    "chunk_text": f"{header_base} | Page: {page.page_number}]\n{raw_piece}",
                    "confidence": conf,
                    "extraction_method": page.extraction_method,
                }
            )

    # Index structured facts as a compact summary chunk per page if page text was sparse/empty
    pages_with_chunks = {c["page_number"] for c in chunks}
    facts_by_page: dict[int, list[str]] = {}
    for fact in doc.facts:
        val = fact.extracted_value or fact.original_wording or fact.supporting_quote
        if val:
            facts_by_page.setdefault(fact.page_number, []).append(f"{fact.field_name}: {val}")

    for page_num, items in facts_by_page.items():
        if page_num not in pages_with_chunks:
            summary = "; ".join(items)
            chunks.append(
                {
                    "chunk_id": f"{doc.document_id}:p{page_num}:facts",
                    "document_id": doc.document_id,
                    "patient_id": doc.patient_id,
                    "page_number": page_num,
                    "chunk_index": 9999,
                    "raw_text": summary,
                    "chunk_text": f"{header_base} | Page: {page_num} | Extracted Facts]\n{summary}",
                    "confidence": base_conf if base_conf is not None else 0.85,
                    "extraction_method": "structured_facts",
                }
            )

    return chunks
