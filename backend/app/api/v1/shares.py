import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, selectinload

from app.api.v1.documents import _serialize_fact, get_storage
from app.core.auth import get_current_patient, get_optional_patient
from app.db.session import get_db
from app.models.document import Document
from app.models.patient import Patient
from app.models.share_grant import ShareGrant
from app.schemas.document import (
    DocumentDetailResponse,
    DocumentPageResponse,
    DocumentResponse,
    ExplainTermRequest,
    ExplainTermResponse,
)
from app.services.explainer import explain_medical_term
from app.schemas.share import (
    SharedLinkDetailResponse,
    SharedWithMeItem,
    ShareGrantCreate,
    ShareGrantResponse,
)
from app.services.storage import PrivateStorage

router = APIRouter(prefix="/shares", tags=["shares"])


def _serialize_grant(grant: ShareGrant) -> ShareGrantResponse:
    mode = "anyone" if grant.access_mode == "anyone" else "restricted"
    return ShareGrantResponse(
        id=grant.id,
        access_mode=mode,
        recipient_email=grant.recipient_email,
        token=grant.token,
        document_ids=[d.id for d in grant.documents],
        document_names=[d.original_filename for d in grant.documents],
        expires_at=grant.expires_at,
        revoked_at=grant.revoked_at,
        is_active=grant.is_active(),
        created_at=grant.created_at,
    )


def _authorize_link_grant(db: Session, token: str, recipient: Patient | None) -> ShareGrant:
    """Enforce token existence, access_mode (restricted vs anyone), expiry, and revocation."""
    grant = (
        db.query(ShareGrant)
        .options(
            selectinload(ShareGrant.patient),
            selectinload(ShareGrant.documents).selectinload(Document.pages),
            selectinload(ShareGrant.documents).selectinload(Document.facts),
        )
        .filter(ShareGrant.token == token)
        .first()
    )
    if grant is None:
        raise HTTPException(status_code=404, detail="Share link not found.")
    if grant.revoked_at is not None:
        raise HTTPException(status_code=403, detail="This share link has been revoked.")
    if not grant.is_active():
        raise HTTPException(status_code=403, detail="This share link has expired.")
    if grant.access_mode != "anyone":
        if recipient is None or grant.recipient_email != recipient.email:
            raise HTTPException(status_code=403, detail="You are not authorized to access this share link.")
    return grant


@router.post("", response_model=ShareGrantResponse, status_code=status.HTTP_201_CREATED)
def create_share_grant(
    payload: ShareGrantCreate,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> ShareGrantResponse:
    recipient_email: str | None = None
    if payload.access_mode == "restricted":
        cleaned = (payload.recipient_email or "").strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise HTTPException(status_code=422, detail="Enter a valid recipient email address.")
        recipient_email = cleaned

    unique_ids = list(dict.fromkeys(payload.document_ids))
    docs = (
        db.query(Document)
        .filter(Document.patient_id == patient.id, Document.id.in_(unique_ids))
        .all()
    )
    if len(docs) != len(unique_ids):
        raise HTTPException(status_code=404, detail="One or more selected documents were not found.")

    grant = ShareGrant(
        patient_id=patient.id,
        access_mode=payload.access_mode,
        recipient_email=recipient_email,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=payload.expires_in_hours),
        documents=docs,
    )
    db.add(grant)
    db.commit()
    db.refresh(grant)
    return _serialize_grant(grant)


@router.get("", response_model=list[ShareGrantResponse])
def list_my_share_grants(
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> list[ShareGrantResponse]:
    grants = (
        db.query(ShareGrant)
        .options(selectinload(ShareGrant.documents))
        .filter(ShareGrant.patient_id == patient.id)
        .order_by(ShareGrant.created_at.desc())
        .all()
    )
    return [_serialize_grant(g) for g in grants]


@router.post("/{grant_id}/revoke", response_model=ShareGrantResponse)
def revoke_share_grant(
    grant_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
) -> ShareGrantResponse:
    grant = (
        db.query(ShareGrant)
        .options(selectinload(ShareGrant.documents))
        .filter(ShareGrant.id == grant_id, ShareGrant.patient_id == patient.id)
        .first()
    )
    if grant is None:
        raise HTTPException(status_code=404, detail="Share grant not found.")
    if grant.revoked_at is None:
        grant.revoked_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(grant)
    return _serialize_grant(grant)


@router.get("/shared-with-me", response_model=list[SharedWithMeItem])
def list_shared_with_me(
    db: Session = Depends(get_db),
    recipient: Patient = Depends(get_current_patient),
) -> list[SharedWithMeItem]:
    grants = (
        db.query(ShareGrant)
        .options(selectinload(ShareGrant.patient), selectinload(ShareGrant.documents))
        .filter(ShareGrant.recipient_email == recipient.email)
        .order_by(ShareGrant.created_at.desc())
        .all()
    )
    return [
        SharedWithMeItem(
            grant_id=g.id,
            token=g.token,
            owner_name=g.patient.name,
            owner_email=g.patient.email,
            expires_at=g.expires_at,
            document_ids=[d.id for d in g.documents],
            document_names=[d.original_filename for d in g.documents],
        )
        for g in grants
        if g.is_active()
    ]


@router.get("/link/{token}", response_model=SharedLinkDetailResponse)
def get_shared_link(
    token: str,
    db: Session = Depends(get_db),
    recipient: Patient | None = Depends(get_optional_patient),
) -> SharedLinkDetailResponse:
    grant = _authorize_link_grant(db, token, recipient)
    mode = "anyone" if grant.access_mode == "anyone" else "restricted"
    return SharedLinkDetailResponse(
        grant_id=grant.id,
        access_mode=mode,
        token=grant.token,
        owner_name=grant.patient.name,
        recipient_email=grant.recipient_email,
        expires_at=grant.expires_at,
        documents=[
            DocumentDetailResponse(
                **DocumentResponse.model_validate(d).model_dump(),
                pages=[DocumentPageResponse.model_validate(p) for p in d.pages],
                facts=[_serialize_fact(f) for f in d.facts],
            )
            for d in grant.documents
        ],
    )


@router.get("/link/{token}/documents/{document_id}/preview")
def preview_shared_document(
    token: str,
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    recipient: Patient | None = Depends(get_optional_patient),
    storage: PrivateStorage = Depends(get_storage),
) -> FileResponse:
    grant = _authorize_link_grant(db, token, recipient)
    doc = next((d for d in grant.documents if d.id == document_id), None)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found in this share grant.")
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


@router.post("/link/{token}/documents/{document_id}/explain", response_model=ExplainTermResponse)
def explain_shared_document_term(
    token: str,
    document_id: uuid.UUID,
    payload: ExplainTermRequest,
    db: Session = Depends(get_db),
    recipient: Patient | None = Depends(get_optional_patient),
) -> ExplainTermResponse:
    grant = _authorize_link_grant(db, token, recipient)
    doc = next((d for d in grant.documents if d.id == document_id), None)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found in this share grant.")
    if not payload.term.strip():
        raise HTTPException(status_code=422, detail="Enter a medical term to explain.")
    page_text = "\n\n".join(p.extracted_text for p in doc.pages if p.extracted_text)
    full_context = f"{payload.context}\n\n{page_text}".strip() if payload.context else page_text
    try:
        res = explain_medical_term(payload.term, full_context, language=payload.language)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return ExplainTermResponse(
        term=res.term,
        explanation=res.explanation,
        model=res.model,
        uncertainty_noted=res.uncertainty_noted,
    )
