import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.core.auth import get_current_patient
from app.db.session import get_db
from app.models.document import Document
from app.models.patient import Patient
from app.models.timeline_event import TimelineEvent
from app.schemas.timeline import (
    TimelineDateReviewRequest,
    TimelineEventResponse,
    TimelineListResponse,
)

router = APIRouter(prefix="/timeline", tags=["timeline"])


def _serialize(event: TimelineEvent) -> TimelineEventResponse:
    effective = event.corrected_date or event.clinical_event_date
    return TimelineEventResponse(
        id=event.id,
        patient_id=event.patient_id,
        document_id=event.document_id,
        source_page_id=event.source_page_id,
        source_page_number=event.source_page.page_number if event.source_page else None,
        original_filename=event.document.original_filename if event.document else "",
        document_type=event.document.document_type if event.document else "unknown",
        upload_date=event.document.upload_date if event.document else event.created_at,
        event_type=event.event_type,
        event_title=event.event_title,
        event_description=event.event_description,
        clinical_event_date=event.clinical_event_date,
        corrected_date=event.corrected_date,
        effective_date=effective,
        original_date_text=event.original_date_text,
        date_type=event.date_type,
        date_confidence=event.date_confidence,
        date_review_status=event.date_review_status,
        is_duplicate_candidate=event.is_duplicate_candidate,
        duplicate_of_document_id=event.duplicate_of_document_id,
        created_at=event.created_at,
        updated_at=event.updated_at,
    )


def _base_query(db: Session, patient_id: uuid.UUID):
    return (
        db.query(TimelineEvent)
        .options(
            joinedload(TimelineEvent.document),
            joinedload(TimelineEvent.source_page),
        )
        .join(Document, TimelineEvent.document_id == Document.id)
        .filter(TimelineEvent.patient_id == patient_id)
    )


@router.get("", response_model=TimelineListResponse)
def list_timeline(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    event_type: str | None = Query(default=None),
    document_type: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> TimelineListResponse:
    query = _base_query(db, patient.id)
    if event_type:
        query = query.filter(TimelineEvent.event_type == event_type)
    if document_type:
        query = query.filter(Document.document_type == document_type)
    if review_status:
        query = query.filter(TimelineEvent.date_review_status == review_status)

    items = [_serialize(ev) for ev in query.all()]

    dated: list[TimelineEventResponse] = []
    needs_review: list[TimelineEventResponse] = []
    for item in items:
        if item.effective_date is None:
            if date_from is None and date_to is None:
                needs_review.append(item)
            continue
        if date_from and item.effective_date < date_from:
            continue
        if date_to and item.effective_date > date_to:
            continue
        dated.append(item)

    # Sort chronologically by clinical event date (newest first), stable tie-breaker on upload_date + title.
    dated.sort(
        key=lambda e: (e.effective_date or date.min, e.event_type, e.original_filename),
        reverse=True,
    )
    needs_review.sort(key=lambda e: e.created_at, reverse=True)
    return TimelineListResponse(dated_events=dated, needs_review_events=needs_review)


@router.get("/review-required", response_model=list[TimelineEventResponse])
def list_review_required(
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> list[TimelineEventResponse]:
    rows = (
        _base_query(db, patient.id)
        .filter(TimelineEvent.date_review_status == "needs_review")
        .order_by(TimelineEvent.created_at.desc())
        .all()
    )
    return [_serialize(r) for r in rows]


@router.get("/documents/{document_id}", response_model=list[TimelineEventResponse])
def list_document_timeline(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> list[TimelineEventResponse]:
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.patient_id == patient.id)
        .first()
    )
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    rows = (
        _base_query(db, patient.id)
        .filter(TimelineEvent.document_id == document_id)
        .all()
    )
    return [_serialize(r) for r in rows]


@router.get("/{event_id}", response_model=TimelineEventResponse)
def get_timeline_event(
    event_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> TimelineEventResponse:
    row = _base_query(db, patient.id).filter(TimelineEvent.id == event_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Timeline event not found.")
    return _serialize(row)


@router.patch("/{event_id}/review", response_model=TimelineEventResponse)
def review_timeline_event_date(
    event_id: uuid.UUID,
    payload: TimelineDateReviewRequest,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> TimelineEventResponse:
    """Explicit human date review: preserves original_date_text and clinical_event_date."""
    row = _base_query(db, patient.id).filter(TimelineEvent.id == event_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Timeline event not found.")

    row.corrected_date = payload.corrected_date
    row.date_review_status = "corrected"
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return _serialize(row)
