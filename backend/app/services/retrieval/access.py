"""Backend-only authorization resolver for documents, previews, crops, and RAG retrieval.

Never trusts patient_id or allowed_document_ids supplied by the frontend.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.patient import Patient
from app.models.retrieval import DocumentGrant
from app.models.share_grant import ShareGrant, ShareGrantDocument


def get_authorized_document_ids(db: Session, patient: Patient) -> set[uuid.UUID]:
    """Return document IDs owned by the patient OR covered by an active, unrevoked grant."""
    now = datetime.now(timezone.utc)
    email = patient.email.strip().lower()

    owned_ids = {
        row[0]
        for row in db.query(Document.id).filter(Document.patient_id == patient.id).all()
    }
    granted_ids = {
        row[0]
        for row in db.query(DocumentGrant.document_id)
        .filter(
            DocumentGrant.recipient_email == email,
            DocumentGrant.revoked_at.is_(None),
            DocumentGrant.expires_at > now,
        )
        .all()
    }
    share_granted_ids = {
        row[0]
        for row in db.query(ShareGrantDocument.document_id)
        .join(ShareGrant, ShareGrant.id == ShareGrantDocument.grant_id)
        .filter(
            ShareGrant.recipient_email == email,
            ShareGrant.revoked_at.is_(None),
            ShareGrant.expires_at > now,
        )
        .all()
    }
    return owned_ids | granted_ids | share_granted_ids


def is_document_authorized(db: Session, patient: Patient, document_id: uuid.UUID) -> bool:
    return document_id in get_authorized_document_ids(db, patient)
