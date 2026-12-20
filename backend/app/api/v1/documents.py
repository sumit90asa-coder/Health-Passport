from datetime import datetime, timezone
from io import BytesIO
import logging
import uuid

from typing import Literal

import cv2
import fitz  # PyMuPDF
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, Response
from PIL import Image, ImageOps
from sqlalchemy.orm import Session

from app.core.auth import get_current_patient
from app.core.config import get_settings
from app.db.session import get_db
from app.models.document import Document
from app.models.extracted_fact import ExtractedFact
from app.models.patient import Patient
from app.repositories.document_repo import DocumentRepository
from app.schemas.document import (
    DocumentDetailResponse,
    DocumentPageResponse,
    DocumentResponse,
    DocumentStatusResponse,
    ExplainTermRequest,
    ExplainTermResponse,
    ExtractedFactResponse,
    FactCorrectionRequest,
)
from app.services.explainer import explain_medical_term
from app.services.document_processing.handwriting import crop_region
from app.services.document_processing.pipeline import process_document
from app.services.retrieval.access import is_document_authorized
from app.services.document_processing.validator import (
    DocumentValidationError,
    validate_upload,
)
from app.services.storage import PrivateStorage, compute_sha256, sanitize_original_filename

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])


def get_storage() -> PrivateStorage:
    return PrivateStorage()


def _serialize_fact(fact: ExtractedFact) -> ExtractedFactResponse:
    return ExtractedFactResponse(
        id=fact.id,
        document_id=fact.document_id,
        patient_id=fact.patient_id,
        page_id=fact.page_id,
        page_number=fact.page.page_number if fact.page else 0,
        field_name=fact.field_name,
        extracted_value=fact.extracted_value,
        original_wording=fact.original_wording,
        supporting_quote=fact.supporting_quote,
        confidence=fact.confidence,
        verification_status=fact.verification_status,
        review_status=fact.review_status,
        bounding_box=fact.bounding_box,
        extraction_engine=fact.extraction_engine or "embedded_pdf",
        corrected_value=fact.corrected_value,
        corrected_by=fact.corrected_by,
        corrected_at=fact.corrected_at,
        correction_history=list(fact.correction_history or []),
        candidate_readings=list(fact.candidate_readings or []),
        created_at=fact.created_at,
    )


@router.post("/upload", response_model=DocumentDetailResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    ocr_engine: Literal["paddleocr", "deepseek", "hybrid"] = Form("paddleocr"),
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
    storage: PrivateStorage = Depends(get_storage),
) -> DocumentDetailResponse:
    settings = get_settings()
    data = await file.read()

    try:
        validated = validate_upload(file.filename, data, settings.max_upload_bytes)
    except DocumentValidationError as exc:
        logger.info("Rejected upload code=%s status=%d", exc.code, exc.status_code)
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    safe_name = sanitize_original_filename(file.filename)
    storage_key = storage.save(data, validated.canonical_ext)
    checksum = compute_sha256(data)

    repo = DocumentRepository(db)
    doc = Document(
        patient_id=patient.id,
        original_filename=safe_name,
        storage_key=storage_key,
        mime_type=validated.detected_mime,
        document_type="unknown",
        processing_status="uploaded",
        page_count=validated.page_count,
        checksum=checksum,
    )
    doc = repo.create(doc)

    # shortcut: runs synchronously in-request for single-user prototype; move to a background worker for large batches.
    processed = process_document(db, doc.id, storage, ocr_engine=ocr_engine)
    detail = repo.get_detail_for_patient(processed.id, patient.id)
    if detail is None:
        raise HTTPException(status_code=500, detail="Document could not be loaded after processing.")

    return DocumentDetailResponse(
        **DocumentResponse.model_validate(detail).model_dump(),
        pages=[DocumentPageResponse.model_validate(p) for p in detail.pages],
        facts=[_serialize_fact(f) for f in detail.facts],
    )


@router.get("", response_model=list[DocumentResponse])
def list_documents(
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> list[DocumentResponse]:
    docs = DocumentRepository(db).list_for_patient(patient.id)
    return [DocumentResponse.model_validate(d) for d in docs]


@router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> DocumentDetailResponse:
    detail = DocumentRepository(db).get_detail_for_patient(document_id, patient.id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return DocumentDetailResponse(
        **DocumentResponse.model_validate(detail).model_dump(),
        pages=[DocumentPageResponse.model_validate(p) for p in detail.pages],
        facts=[_serialize_fact(f) for f in detail.facts],
    )


@router.get("/{document_id}/status", response_model=DocumentStatusResponse)
def get_document_status(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> DocumentStatusResponse:
    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc is None or not is_document_authorized(db, patient, doc.id):
        raise HTTPException(status_code=404, detail="Document not found.")
    return DocumentStatusResponse.model_validate(doc)


@router.get("/{document_id}/pages", response_model=list[DocumentPageResponse])
def get_document_pages(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> list[DocumentPageResponse]:
    pages = DocumentRepository(db).get_pages_for_patient(document_id, patient.id)
    if pages is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return [DocumentPageResponse.model_validate(p) for p in pages]


@router.get("/{document_id}/facts", response_model=list[ExtractedFactResponse])
def get_document_facts(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> list[ExtractedFactResponse]:
    facts = DocumentRepository(db).get_facts_for_patient(document_id, patient.id)
    if facts is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return [_serialize_fact(f) for f in facts]


@router.patch("/{document_id}/facts/{fact_id}/review", response_model=ExtractedFactResponse)
def correct_extracted_fact(
    document_id: uuid.UUID,
    fact_id: uuid.UUID,
    payload: FactCorrectionRequest,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> ExtractedFactResponse:
    """Explicit manual correction preserving original extraction and full correction history."""
    cleaned = payload.corrected_value.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Corrected value cannot be empty.")

    fact = (
        db.query(ExtractedFact)
        .filter(
            ExtractedFact.id == fact_id,
            ExtractedFact.document_id == document_id,
            ExtractedFact.patient_id == patient.id,
        )
        .first()
    )
    if fact is None:
        raise HTTPException(status_code=404, detail="Extracted fact not found.")

    now = datetime.now(timezone.utc)
    previous = fact.corrected_value if fact.corrected_value is not None else fact.extracted_value
    history = list(fact.correction_history or [])
    history.append(
        {
            "previous_value": previous,
            "corrected_value": cleaned,
            "corrected_by": patient.email,
            "corrected_at": now.isoformat(),
            "note": payload.note,
        }
    )
    fact.corrected_value = cleaned
    fact.corrected_by = patient.email
    fact.corrected_at = now
    fact.correction_history = history
    fact.review_status = "verified"
    db.commit()
    db.refresh(fact)
    return _serialize_fact(fact)


@router.get("/{document_id}/crop")
def preview_document_crop(
    document_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    x1: float = Query(..., ge=0.0, le=1.0),
    y1: float = Query(..., ge=0.0, le=1.0),
    x2: float = Query(..., ge=0.0, le=1.0),
    y2: float = Query(..., ge=0.0, le=1.0),
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
    storage: PrivateStorage = Depends(get_storage),
) -> Response:
    """Render an original-resolution region crop for human review without modifying the source file."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc is None or not is_document_authorized(db, patient, doc.id):
        raise HTTPException(status_code=404, detail="Document not found.")
    try:
        path = storage.resolve_path(doc.storage_key)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Document file unavailable.") from exc
    if not path.exists():
        raise HTTPException(status_code=404, detail="Document file unavailable.")

    data = path.read_bytes()
    if doc.mime_type == "application/pdf":
        pdf = fitz.open(stream=data, filetype="pdf")
        try:
            if page > pdf.page_count:
                raise HTTPException(status_code=404, detail="Requested page not found.")
            pix = pdf[page - 1].get_pixmap(dpi=200)
            png_bytes = pix.tobytes("png")
        finally:
            pdf.close()
        with Image.open(BytesIO(png_bytes)) as img:
            bgr = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)
    else:
        with Image.open(BytesIO(data)) as img:
            oriented = ImageOps.exif_transpose(img).convert("RGB")
            bgr = cv2.cvtColor(np.array(oriented), cv2.COLOR_RGB2BGR)

    try:
        crop_bgr, _ = crop_region(bgr, [x1, y1, x2, y2], page_number=page, upscale=2.0)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ok, buf = cv2.imencode(".png", crop_bgr)
    if not ok:
        raise HTTPException(status_code=500, detail="Could not encode crop preview.")
    return Response(
        content=buf.tobytes(),
        media_type="image/png",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/{document_id}/preview")
def preview_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
    storage: PrivateStorage = Depends(get_storage),
) -> FileResponse:
    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc is None or not is_document_authorized(db, patient, doc.id):
        raise HTTPException(status_code=404, detail="Document not found.")
    try:
        path = storage.resolve_path(doc.storage_key)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Document file unavailable.") from exc
    if not path.exists():
        raise HTTPException(status_code=404, detail="Document file unavailable.")
    return FileResponse(
        path=path,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{doc.original_filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/{document_id}/explain", response_model=ExplainTermResponse)
def explain_document_term(
    document_id: uuid.UUID,
    payload: ExplainTermRequest,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> ExplainTermResponse:
    doc = DocumentRepository(db).get_detail_for_patient(document_id, patient.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    if not payload.term.strip():
        raise HTTPException(status_code=422, detail="Enter a medical term to explain.")
    page_text = "\n\n".join(p.extracted_text for p in doc.pages if p.extracted_text)
    full_context = f"{payload.context}\n\n{page_text}".strip() if payload.context else page_text
    try:
        res = explain_medical_term(payload.term, full_context, language=payload.language)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return ExplainTermResponse(
        term=res.term,
        explanation=res.explanation,
        model=res.model,
        uncertainty_noted=res.uncertainty_noted,
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
    storage: PrivateStorage = Depends(get_storage),
) -> None:
    repo = DocumentRepository(db)
    doc = repo.get_for_patient(document_id, patient.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    storage_key = doc.storage_key
    repo.delete(doc)
    try:
        storage.delete(storage_key)
    except ValueError:
        logger.warning("Skipped deleting invalid storage key for document id=%s", document_id)
