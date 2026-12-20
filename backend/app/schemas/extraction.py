from typing import Literal
from pydantic import BaseModel, Field

DocumentType = Literal["prescription", "lab_report", "discharge_summary", "unknown"]


class CandidateFact(BaseModel):
    field_name: str
    extracted_value: str | None = None
    original_wording: str = ""
    supporting_quote: str = ""
    page_number: int = Field(ge=1)
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    # Optional metadata used by the verifier for lab table row integrity.
    test_name: str | None = None
    unit: str | None = None


class ClassificationResult(BaseModel):
    document_type: DocumentType
    confidence: float = Field(ge=0.0, le=1.0)
    needs_review: bool = False
    reasons: list[str] = Field(default_factory=list)


class ExtractionOutput(BaseModel):
    facts: list[CandidateFact] = Field(default_factory=list)
    provider: str = "deterministic_fallback"
    warnings: list[str] = Field(default_factory=list)
