from typing import Literal
from pydantic import BaseModel, Field


class IngestPage(BaseModel):
    page_number: int = Field(ge=1)
    extracted_text: str = ""
    extraction_method: str = "unknown"


class IngestFact(BaseModel):
    field_name: str = Field(min_length=1, max_length=80)
    extracted_value: str | None = None
    original_wording: str = ""
    supporting_quote: str = ""
    page_number: int = Field(default=1, ge=1)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    verification_status: str = "unverified"


class IngestDocumentRequest(BaseModel):
    document_id: str = Field(min_length=1)
    patient_id: str = Field(min_length=1)
    original_filename: str = Field(min_length=1)
    document_type: str = "unknown"
    upload_date: str = Field(min_length=1)
    classification_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    pages: list[IngestPage] = Field(default_factory=list)
    facts: list[IngestFact] = Field(default_factory=list)


class IngestResponse(BaseModel):
    document_id: str
    patient_id: str
    chunks_indexed: int
    facts_indexed: int


class AccessScope(BaseModel):
    is_owner: bool = True
    allowed_document_ids: list[str] | None = None
    allowed_document_types: list[str] | None = None
    date_from: str | None = None
    date_to: str | None = None


class QueryRequest(BaseModel):
    patient_id: str = Field(min_length=1)
    query: str = Field(min_length=1, max_length=1000)
    mode: Literal["simple", "clinical"] = "simple"
    response_language: str | None = None
    top_k: int = Field(default=8, ge=1, le=20)
    access_scope: AccessScope = Field(default_factory=AccessScope)


class Citation(BaseModel):
    citation_id: str
    document_id: str
    original_filename: str
    document_type: str
    upload_date: str
    page_number: int
    quote: str
    confidence: float | None = None


class QueryClaim(BaseModel):
    statement: str
    citation_ids: list[str] = Field(default_factory=list)


class QueryResponse(BaseModel):
    answer: str
    claims: list[QueryClaim] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    not_found: bool = False
    uncertainty_or_conflicts: str | None = None
