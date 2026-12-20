import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.document import DocumentDetailResponse


class ShareGrantCreate(BaseModel):
    recipient_email: str = Field(min_length=3, max_length=320)
    document_ids: list[uuid.UUID] = Field(min_length=1)
    expires_in_hours: int = Field(default=24, ge=1, le=720)


class ShareGrantResponse(BaseModel):
    id: uuid.UUID
    recipient_email: str
    token: str
    document_ids: list[uuid.UUID]
    document_names: list[str]
    expires_at: datetime
    revoked_at: datetime | None
    is_active: bool
    created_at: datetime


class SharedWithMeItem(BaseModel):
    grant_id: uuid.UUID
    token: str
    owner_name: str
    owner_email: str
    expires_at: datetime
    document_ids: list[uuid.UUID]
    document_names: list[str]


class SharedLinkDetailResponse(BaseModel):
    grant_id: uuid.UUID
    token: str
    owner_name: str
    recipient_email: str
    expires_at: datetime
    documents: list[DocumentDetailResponse]
