import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    original_filename: str
    mime_type: str
    document_type: str
    classification_confidence: float | None = None
    upload_date: datetime
    processing_status: str
    processing_error: str | None = None
    page_count: int
    checksum: str
    created_at: datetime


class DocumentStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    processing_status: str
    document_type: str
    classification_confidence: float | None = None
    page_count: int
    processing_error: str | None = None


class DocumentPageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    page_number: int
    extracted_text: str
    extraction_method: str
    processing_status: str


class ExtractedFactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    patient_id: uuid.UUID
    page_id: uuid.UUID
    page_number: int
    field_name: str
    extracted_value: str | None = None
    original_wording: str
    supporting_quote: str
    confidence: float
    verification_status: str
    review_status: str
    created_at: datetime


class DocumentDetailResponse(DocumentResponse):
    pages: list[DocumentPageResponse] = []
    facts: list[ExtractedFactResponse] = []
