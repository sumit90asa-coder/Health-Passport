from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from io import BytesIO
import logging
import os
import uuid

import cv2
import numpy as np
from PIL import Image, ImageOps
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.document import Document
from app.models.document_page import DocumentPage
from app.models.extracted_fact import ExtractedFact
from app.services.document_processing.classifier import classify_document
from app.services.document_processing.extractor import (
    LLMExtractionProvider,
    get_extraction_provider,
)
from app.services.document_processing.handwriting import (
    GeminiVisionProvider,
    GoogleVisionProvider,
    HandwritingCandidate,
    compare_candidates,
    crop_region,
    select_low_confidence_lines,
)
from app.services.document_processing.ocr import (
    DisabledOCRProvider,
    OCRLine,
    OCRProvider,
    PaddleOCRProvider,
)
from app.services.document_processing.pdf_extractor import (
    extract_page_from_image,
    extract_pages_from_pdf,
)
from app.services.document_processing.verifier import verify_fact
from app.services.storage import PrivateStorage
from app.services.retrieval.indexer import index_document_chunks
from app.services.timeline.builder import rebuild_timeline_for_document

logger = logging.getLogger(__name__)


@lru_cache
def _cached_paddle_ocr(lang: str) -> PaddleOCRProvider:
    return PaddleOCRProvider(lang=lang)


def build_default_ocr_provider() -> OCRProvider:
    settings = get_settings()
    if not settings.ocr_enabled:
        return DisabledOCRProvider()
    # Reuse loaded PaddleOCR model across uploads instead of reloading on every request.
    return _cached_paddle_ocr(settings.ocr_lang)


def process_document(
    db: Session,
    document_id: uuid.UUID,
    storage: PrivateStorage,
    ocr_provider: OCRProvider | None = None,
    llm_provider: LLMExtractionProvider | None = None,
) -> Document:
    """Run extraction, classification, structured fact extraction, and evidence verification."""
    settings = get_settings()
    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc is None:
        raise ValueError(f"Document {document_id} not found")

    ocr = ocr_provider or build_default_ocr_provider()
    extractor = llm_provider or get_extraction_provider(settings.llm_provider, settings.llm_api_key)

    try:
        _set_status(db, doc, "extracting")
        file_bytes = storage.resolve_path(doc.storage_key).read_bytes()

        if doc.mime_type == "application/pdf":
            extracted_pages = extract_pages_from_pdf(
                file_bytes,
                ocr_provider=ocr,
                min_embedded_chars=settings.ocr_min_text_chars,
            )
        else:
            extracted_pages = extract_page_from_image(file_bytes, ocr_provider=ocr)

        # Clear any prior rows when reprocessing.
        db.query(ExtractedFact).filter(ExtractedFact.document_id == doc.id).delete()
        db.query(DocumentPage).filter(DocumentPage.document_id == doc.id).delete()
        db.flush()

        page_models: dict[int, DocumentPage] = {}
        page_texts: dict[int, str] = {}
        page_lines: dict[int, list[OCRLine]] = {}
        any_page_needs_review = False
        warnings: list[str] = []

        for page_data in extracted_pages:
            page_status = "reviewing" if page_data.needs_review else "completed"
            page_row = DocumentPage(
                document_id=doc.id,
                page_number=page_data.page_number,
                extracted_text=page_data.text,
                extraction_method=page_data.extraction_method,
                processing_status=page_status,
            )
            db.add(page_row)
            db.flush()
            page_models[page_data.page_number] = page_row
            page_texts[page_data.page_number] = page_data.text
            page_lines[page_data.page_number] = page_data.lines
            if page_data.needs_review:
                any_page_needs_review = True
            if page_data.warning:
                warnings.append(f"Page {page_data.page_number}: {page_data.warning}")

        doc.page_count = len(extracted_pages)
        _set_status(db, doc, "classifying")

        full_text = "\n\n".join(p.text for p in extracted_pages)
        classification = classify_document(full_text)
        doc.document_type = classification.document_type
        doc.classification_confidence = classification.confidence

        extraction = extractor.extract(
            classification.document_type,
            [(p.page_number, p.text) for p in extracted_pages],
        )

        any_fact_needs_review = False
        for candidate in extraction.facts:
            target_page = page_models.get(candidate.page_number)
            if target_page is None:
                continue
            verification = verify_fact(candidate, page_texts.get(candidate.page_number, ""))
            if verification.review_status != "verified":
                any_fact_needs_review = True

            bbox = _match_bounding_box(
                candidate.supporting_quote,
                page_lines.get(candidate.page_number, []),
            )
            db.add(
                ExtractedFact(
                    document_id=doc.id,
                    patient_id=doc.patient_id,
                    page_id=target_page.id,
                    field_name=candidate.field_name,
                    extracted_value=candidate.extracted_value,
                    original_wording=candidate.original_wording,
                    supporting_quote=candidate.supporting_quote,
                    confidence=candidate.confidence,
                    verification_status=verification.verification_status,
                    review_status=verification.review_status,
                    bounding_box=bbox,
                    extraction_engine=target_page.extraction_method,
                )
            )

        # Hybrid handwriting review: always invoke configured secondary provider so availability/errors are recorded honestly.
        hw_threshold = float(os.getenv("HANDWRITING_CONFIDENCE_THRESHOLD", str(settings.handwriting_confidence_threshold)))
        # Prefer fast Google Cloud Vision DOCUMENT_TEXT_DETECTION (~1s) when configured, else Gemini Vision.
        gcv_key = os.getenv("GOOGLE_VISION_API_KEY") or settings.google_vision_api_key
        secondary_provider = GoogleVisionProvider() if gcv_key.strip() else GeminiVisionProvider()
        orig_bgr = None
        if doc.mime_type != "application/pdf":
            try:
                with Image.open(BytesIO(file_bytes)) as img:
                    orig_bgr = cv2.cvtColor(
                        np.array(ImageOps.exif_transpose(img).convert("RGB")),
                        cv2.COLOR_RGB2BGR,
                    )
            except Exception:
                orig_bgr = None

        for page_num, lines in page_lines.items():
            target_page = page_models.get(page_num)
            if target_page is None or not lines:
                continue
            low_lines = select_low_confidence_lines(lines, threshold=hw_threshold)
            # Run secondary provider crops concurrently so latency is ~1 call instead of N sequential calls.
            crops: dict[int, tuple[np.ndarray | None, object | None, str | None]] = {}
            if orig_bgr is not None:
                for idx, ln in enumerate(low_lines):
                    if not ln.bbox:
                        crops[idx] = (None, None, "Missing bounding box.")
                        continue
                    try:
                        cbgr, meta = crop_region(orig_bgr, ln.bbox, page_number=page_num)
                        crops[idx] = (cbgr, meta, None)
                    except ValueError as exc:
                        crops[idx] = (None, None, f"Crop failed: {exc}")

            def _call_secondary(idx: int) -> HandwritingCandidate:
                cbgr, meta, err = crops.get(idx, (None, None, "Original image unavailable."))
                if err or cbgr is None:
                    return HandwritingCandidate(
                        provider=secondary_provider.name,
                        text="",
                        confidence=0.0,
                        available=False,
                        error=err or "Original image unavailable.",
                    )
                return secondary_provider.extract_line(cbgr, metadata=meta)  # type: ignore[arg-type]

            secondary_results: dict[int, HandwritingCandidate] = {}
            if low_lines and orig_bgr is not None:
                with ThreadPoolExecutor(max_workers=min(3, len(low_lines))) as pool:
                    futures = {idx: pool.submit(_call_secondary, idx) for idx in range(len(low_lines))}
                    for idx, fut in futures.items():
                        secondary_results[idx] = fut.result()

            for idx, ln in enumerate(low_lines):
                candidates: list[HandwritingCandidate] = [
                    HandwritingCandidate(
                        provider=ln.engine,
                        text=ln.text,
                        confidence=ln.confidence,
                        available=True,
                    )
                ]
                if idx in secondary_results:
                    candidates.append(secondary_results[idx])
                comparison = compare_candidates(candidates)
                any_fact_needs_review = True
                db.add(
                    ExtractedFact(
                        document_id=doc.id,
                        patient_id=doc.patient_id,
                        page_id=target_page.id,
                        field_name="handwritten_region_review",
                        extracted_value=ln.text,
                        original_wording=ln.text,
                        supporting_quote=ln.text,
                        confidence=ln.confidence,
                        verification_status=comparison["status"],
                        review_status="needs_review",
                        bounding_box=ln.bbox,
                        extraction_engine=ln.engine,
                        candidate_readings=comparison["candidates"],
                    )
                )

        # A prescription with zero extracted medications is incomplete and must be reviewed.
        missing_core_content = (
            doc.document_type == "prescription"
            and not any(f.field_name == "medication_name" and f.extracted_value for f in extraction.facts)
        )
        needs_review = (
            any_page_needs_review
            or classification.needs_review
            or any_fact_needs_review
            or missing_core_content
            or not extraction.facts
        )
        doc.processing_status = "reviewing" if needs_review else "completed"
        doc.processing_error = "; ".join(warnings) if warnings else None
        db.commit()
        db.refresh(doc)
        rebuild_timeline_for_document(db, doc)
        index_document_chunks(db, doc)
        logger.info(
            "Processed document id=%s type=%s status=%s pages=%d facts=%d",
            doc.id,
            doc.document_type,
            doc.processing_status,
            doc.page_count,
            len(extraction.facts),
        )
        return doc
    except Exception as exc:
        db.rollback()
        logger.exception("Document processing failed for id=%s", document_id)
        doc = db.query(Document).filter(Document.id == document_id).first()
        if doc is not None:
            doc.processing_status = "failed"
            doc.processing_error = f"Processing failed: {type(exc).__name__}"
            db.commit()
            db.refresh(doc)
            return doc
        raise


def _set_status(db: Session, doc: Document, status: str) -> None:
    doc.processing_status = status
    db.commit()
    db.refresh(doc)


def _match_bounding_box(quote: str, lines: list[OCRLine]) -> list[float] | None:
    target = quote.strip().lower()
    if not target or not lines:
        return None
    for line in lines:
        if line.bbox and line.text.strip().lower() == target:
            return line.bbox
    for line in lines:
        lt = line.text.strip().lower()
        if line.bbox and len(lt) >= 4 and (target in lt or lt in target):
            return line.bbox
    return None
