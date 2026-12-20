import uuid
from sqlalchemy.orm import Session, joinedload

from app.models.document import Document
from app.models.document_page import DocumentPage
from app.models.extracted_fact import ExtractedFact


class DocumentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, document: Document) -> Document:
        self.db.add(document)
        self.db.commit()
        self.db.refresh(document)
        return document

    def list_for_patient(self, patient_id: uuid.UUID) -> list[Document]:
        return (
            self.db.query(Document)
            .filter(Document.patient_id == patient_id)
            .order_by(Document.created_at.desc())
            .all()
        )

    def get_for_patient(self, document_id: uuid.UUID, patient_id: uuid.UUID) -> Document | None:
        return (
            self.db.query(Document)
            .filter(Document.id == document_id, Document.patient_id == patient_id)
            .first()
        )

    def get_detail_for_patient(
        self, document_id: uuid.UUID, patient_id: uuid.UUID
    ) -> Document | None:
        return (
            self.db.query(Document)
            .options(
                joinedload(Document.pages),
                joinedload(Document.facts).joinedload(ExtractedFact.page),
            )
            .filter(Document.id == document_id, Document.patient_id == patient_id)
            .first()
        )

    def get_pages_for_patient(
        self, document_id: uuid.UUID, patient_id: uuid.UUID
    ) -> list[DocumentPage] | None:
        doc = self.get_for_patient(document_id, patient_id)
        if doc is None:
            return None
        return (
            self.db.query(DocumentPage)
            .filter(DocumentPage.document_id == doc.id)
            .order_by(DocumentPage.page_number)
            .all()
        )

    def get_facts_for_patient(
        self, document_id: uuid.UUID, patient_id: uuid.UUID
    ) -> list[ExtractedFact] | None:
        doc = self.get_for_patient(document_id, patient_id)
        if doc is None:
            return None
        return (
            self.db.query(ExtractedFact)
            .options(joinedload(ExtractedFact.page))
            .filter(ExtractedFact.document_id == doc.id, ExtractedFact.patient_id == patient_id)
            .order_by(ExtractedFact.created_at)
            .all()
        )

    def delete(self, document: Document) -> None:
        self.db.delete(document)
        self.db.commit()
