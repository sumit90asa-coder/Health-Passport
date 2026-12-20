import uuid
from datetime import date, datetime
from pydantic import BaseModel, ConfigDict


class TimelineEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    document_id: uuid.UUID
    source_page_id: uuid.UUID | None = None
    source_page_number: int | None = None
    original_filename: str
    document_type: str
    upload_date: datetime
    event_type: str
    event_title: str
    event_description: str
    clinical_event_date: date | None = None
    corrected_date: date | None = None
    effective_date: date | None = None
    original_date_text: str | None = None
    date_type: str
    date_confidence: float
    date_review_status: str
    is_duplicate_candidate: bool
    duplicate_of_document_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class TimelineListResponse(BaseModel):
    dated_events: list[TimelineEventResponse]
    needs_review_events: list[TimelineEventResponse]


class TimelineDateReviewRequest(BaseModel):
    corrected_date: date
    note: str | None = None
