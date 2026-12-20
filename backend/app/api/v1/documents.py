import logging
import uuid

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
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
    ExtractedFactResponse,
)
from app.services.document_processing.pipeline import process_document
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
        created_at=fact.created_at,
    )


@router.post("/upload", response_model=DocumentDetailResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    ocr_engine: Literal["paddleocr", "deepseek"] = Form("paddleocr"),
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
    doc = DocumentRepository(db).get_for_patient(document_id, patient.id)
    if doc is None:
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


@router.get("/{document_id}/preview")
def preview_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
    storage: PrivateStorage = Depends(get_storage),
) -> FileResponse:
    doc = DocumentRepository(db).get_for_patient(document_id, patient.id)
    if doc is None:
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
