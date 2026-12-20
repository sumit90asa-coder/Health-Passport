import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ExtractedFact(Base):
    __tablename__ = "extracted_facts"
    __table_args__ = (
        Index("ix_extracted_facts_doc_field", "document_id", "field_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    page_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("document_pages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    field_name: Mapped[str] = mapped_column(String(80), nullable=False)
    extracted_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_wording: Mapped[str] = mapped_column(Text, nullable=False, default="")
    supporting_quote: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unverified")
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="needs_review")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    document: Mapped["Document"] = relationship(back_populates="facts")
    patient: Mapped["Patient"] = relationship(back_populates="extracted_facts")
    page: Mapped["DocumentPage"] = relationship(back_populates="facts")
