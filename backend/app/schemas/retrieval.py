from typing import Literal
import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    conversation_id: uuid.UUID | None = None
    language: Literal["en", "hi", "mr", "sd", "kn"] | None = None


class CitationItem(BaseModel):
    document_id: str
    document_name: str
    page_number: int
    chunk_id: str
    supporting_text: str


class AskResponse(BaseModel):
    conversation_id: uuid.UUID
    answer: str
    citations: list[CitationItem]
    insufficient_evidence: bool


class RetrievalMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    citations: list[dict]
    insufficient_evidence: bool
    created_at: datetime


class RetrievalConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class RetrievalConversationDetailResponse(RetrievalConversationResponse):
    messages: list[RetrievalMessageResponse] = []


class IndexStatusResponse(BaseModel):
    document_id: uuid.UUID
    chunks_indexed: int
    indexed: bool


class CreateGrantRequest(BaseModel):
    document_id: uuid.UUID
    recipient_email: str = Field(min_length=3, max_length=320)
    expires_at: datetime


class GrantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    document_id: uuid.UUID
    recipient_email: str
    expires_at: datetime
    revoked_at: datetime | None = None
    created_at: datetime
