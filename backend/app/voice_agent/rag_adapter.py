"""Narrowly scoped demonstration adapter over the existing Health Passport RAG pipeline.

Guarantees:
- Never replaces or duplicates RAG logic — calls `answer_question()` directly.
- Binds retrieval strictly to the call session's resolved `patient_id` (cannot be overridden by caller/LLM).
- Refuses Patient ID-only access in production environments.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models.patient import Patient
from app.services.retrieval.engine import RetrievalAnswer, answer_question
from app.voice_agent.config import ensure_demo_mode_allowed


@dataclass(frozen=True)
class CallRagResult:
    answer: str
    citations: list[dict]
    insufficient_evidence: bool
    source_doc_type: str | None = None


def query_patient_records(
    db: Session,
    patient_id: uuid.UUID,
    question: str,
    language: str,
) -> CallRagResult:
    """Retrieve grounded evidence strictly for `patient_id` using the existing RAG engine."""
    ensure_demo_mode_allowed()
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if patient is None:
        return CallRagResult(answer="", citations=[], insufficient_evidence=True)

    rag_lang = language if language in ("en", "hi", "mr") else "en"
    res: RetrievalAnswer = answer_question(db, patient, question, language=rag_lang)  # type: ignore[arg-type]

    # Classify source naturally without reading raw filenames or UUIDs aloud.
    source_doc_type: str | None = None
    if res.citations:
        first_name = str(res.citations[0].get("document_name", "")).lower()
        if "discharge" in first_name:
            source_doc_type = "discharge_summary"
        elif "lab" in first_name or "report" in first_name:
            source_doc_type = "lab_report"
        elif "rx" in first_name or "prescrip" in first_name:
            source_doc_type = "prescription"
        else:
            source_doc_type = "generic"

    return CallRagResult(
        answer=res.answer,
        citations=res.citations,
        insufficient_evidence=res.insufficient_evidence,
        source_doc_type=source_doc_type,
    )
