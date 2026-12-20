import logging
import uuid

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
from app.services.document_processing.ocr import (
    DisabledOCRProvider,
    OCRProvider,
    PaddleOCRProvider,
)
from app.services.document_processing.pdf_extractor import (
    extract_page_from_image,
    extract_pages_from_pdf,
)
from app.services.document_processing.verifier import verify_fact
from app.services.storage import PrivateStorage
from app.services.timeline.builder import rebuild_timeline_for_document

logger = logging.getLogger(__name__)


def build_default_ocr_provider() -> OCRProvider:
    settings = get_settings()
    if not settings.ocr_enabled:
        return DisabledOCRProvider()
    return PaddleOCRProvider(lang=settings.ocr_lang)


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
                )
            )

        needs_review = (
            any_page_needs_review
            or classification.needs_review
            or any_fact_needs_review
            or not extraction.facts
        )
        doc.processing_status = "reviewing" if needs_review else "completed"
        doc.processing_error = "; ".join(warnings) if warnings else None
        db.commit()
        db.refresh(doc)
        rebuild_timeline_for_document(db, doc)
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
