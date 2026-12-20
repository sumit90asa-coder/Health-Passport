import uuid
from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class TimelineEvent(Base):
    __tablename__ = "timeline_events"
    __table_args__ = (
        Index("ix_timeline_events_patient_date", "patient_id", "clinical_event_date"),
        Index("ix_timeline_events_patient_review", "patient_id", "date_review_status"),
        Index("ix_timeline_events_doc_type", "document_id", "event_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_page_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("document_pages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    event_title: Mapped[str] = mapped_column(String(200), nullable=False)
    event_description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Never populated from upload_date; stays NULL when undated or ambiguous.
    clinical_event_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    original_date_text: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # Populated ONLY by explicit human review action; preserves original fields.
    corrected_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_type: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    date_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    date_review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="needs_review")
    is_duplicate_candidate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    duplicate_of_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    document: Mapped["Document"] = relationship(foreign_keys=[document_id])
    duplicate_of_document: Mapped["Document | None"] = relationship(
        foreign_keys=[duplicate_of_document_id]
    )
    source_page: Mapped["DocumentPage | None"] = relationship(foreign_keys=[source_page_id])
