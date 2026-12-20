import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.core.auth import get_current_patient
from app.db.session import get_db
from app.models.document import Document
from app.models.patient import Patient
from app.models.retrieval import (
    DocumentChunk,
    DocumentGrant,
    RetrievalConversation,
    RetrievalMessage,
)
from app.schemas.retrieval import (
    AskRequest,
    AskResponse,
    CitationItem,
    CreateGrantRequest,
    GrantResponse,
    IndexStatusResponse,
    RetrievalConversationDetailResponse,
    RetrievalConversationResponse,
    RetrievalMessageResponse,
)
from app.services.retrieval.access import get_authorized_document_ids
from app.services.retrieval.engine import answer_question
from app.services.retrieval.indexer import index_document_chunks

router = APIRouter(prefix="/retrieval", tags=["retrieval"])


@router.post("/ask", response_model=AskResponse)
def ask_records(
    payload: AskRequest,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> AskResponse:
    owner_email = patient.email.strip().lower()
    conv: RetrievalConversation | None = None
    if payload.conversation_id is not None:
        conv = (
            db.query(RetrievalConversation)
            .filter(
                RetrievalConversation.id == payload.conversation_id,
                RetrievalConversation.owner_email == owner_email,
            )
            .first()
        )
        if conv is None:
            raise HTTPException(status_code=404, detail="Conversation not found.")
    else:
        conv = RetrievalConversation(
            owner_email=owner_email,
            title=payload.question.strip()[:80],
        )
        db.add(conv)
        db.flush()

    result = answer_question(db, patient, payload.question, language=payload.language)

    db.add(
        RetrievalMessage(
            conversation_id=conv.id,
            role="user",
            content=payload.question.strip(),
            citations=[],
            insufficient_evidence=False,
        )
    )
    db.add(
        RetrievalMessage(
            conversation_id=conv.id,
            role="assistant",
            content=result.answer,
            citations=result.citations,
            insufficient_evidence=result.insufficient_evidence,
        )
    )
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()

    return AskResponse(
        conversation_id=conv.id,
        answer=result.answer,
        citations=[CitationItem(**c) for c in result.citations],
        insufficient_evidence=result.insufficient_evidence,
    )


@router.get("/conversations", response_model=list[RetrievalConversationResponse])
def list_conversations(
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> list[RetrievalConversationResponse]:
    rows = (
        db.query(RetrievalConversation)
        .filter(RetrievalConversation.owner_email == patient.email.strip().lower())
        .order_by(RetrievalConversation.updated_at.desc())
        .all()
    )
    return [RetrievalConversationResponse.model_validate(r) for r in rows]


@router.get("/conversations/{conversation_id}", response_model=RetrievalConversationDetailResponse)
def get_conversation(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> RetrievalConversationDetailResponse:
    conv = (
        db.query(RetrievalConversation)
        .options(joinedload(RetrievalConversation.messages))
        .filter(
            RetrievalConversation.id == conversation_id,
            RetrievalConversation.owner_email == patient.email.strip().lower(),
        )
        .first()
    )
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    # Revalidate citations against CURRENT authorization so revoked/expired docs never leak via history.
    authorized_ids = {str(uid) for uid in get_authorized_document_ids(db, patient)}
    filtered_messages: list[RetrievalMessageResponse] = []
    for msg in conv.messages:
        if msg.role == "assistant" and msg.citations:
            allowed_cits = [c for c in msg.citations if c.get("document_id") in authorized_ids]
            if not allowed_cits:
                filtered_messages.append(
                    RetrievalMessageResponse(
                        id=msg.id,
                        role=msg.role,
                        content="Insufficient evidence: I could not find this information in the medical records available to you.",
                        citations=[],
                        insufficient_evidence=True,
                        created_at=msg.created_at,
                    )
                )
                continue
            filtered_messages.append(
                RetrievalMessageResponse(
                    id=msg.id,
                    role=msg.role,
                    content=msg.content if len(allowed_cits) == len(msg.citations) else "\n".join(
                        f"{c['supporting_text']} [{c['document_name']}, Page {c['page_number']}]"
                        for c in allowed_cits
                    ),
                    citations=allowed_cits,
                    insufficient_evidence=False,
                    created_at=msg.created_at,
                )
            )
        else:
            filtered_messages.append(RetrievalMessageResponse.model_validate(msg))

    return RetrievalConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=filtered_messages,
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> None:
    conv = (
        db.query(RetrievalConversation)
        .filter(
            RetrievalConversation.id == conversation_id,
            RetrievalConversation.owner_email == patient.email.strip().lower(),
        )
        .first()
    )
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(conv)
    db.commit()


@router.post("/documents/{document_id}/index", response_model=IndexStatusResponse)
def reindex_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> IndexStatusResponse:
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.patient_id == patient.id)
        .first()
    )
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    count = index_document_chunks(db, doc)
    return IndexStatusResponse(document_id=doc.id, chunks_indexed=count, indexed=count > 0)


@router.get("/documents/{document_id}/index-status", response_model=IndexStatusResponse)
def get_index_status(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> IndexStatusResponse:
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.patient_id == patient.id)
        .first()
    )
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    count = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).count()
    return IndexStatusResponse(document_id=doc.id, chunks_indexed=count, indexed=count > 0)


@router.post("/grants", response_model=GrantResponse, status_code=status.HTTP_201_CREATED)
def create_grant(
    payload: CreateGrantRequest,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> GrantResponse:
    doc = (
        db.query(Document)
        .filter(Document.id == payload.document_id, Document.patient_id == patient.id)
        .first()
    )
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    grant = DocumentGrant(
        patient_id=patient.id,
        document_id=doc.id,
        recipient_email=payload.recipient_email.strip().lower(),
        expires_at=payload.expires_at,
    )
    db.add(grant)
    db.commit()
    db.refresh(grant)
    return GrantResponse.model_validate(grant)


@router.post("/grants/{grant_id}/revoke", response_model=GrantResponse)
def revoke_grant(
    grant_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> GrantResponse:
    grant = (
        db.query(DocumentGrant)
        .filter(DocumentGrant.id == grant_id, DocumentGrant.patient_id == patient.id)
        .first()
    )
    if grant is None:
        raise HTTPException(status_code=404, detail="Grant not found.")
    grant.revoked_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(grant)
    return GrantResponse.model_validate(grant)
