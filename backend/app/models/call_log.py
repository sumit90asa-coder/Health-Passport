"""Minimal call metadata model (no recordings, no full medical transcripts)."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def mask_phone(number: str | None) -> str | None:
    raw = (number or "").strip()
    if not raw:
        return None
    if len(raw) <= 4:
        return "***"
    return f"***{raw[-4:]}"


class CallLog(Base):
    __tablename__ = "call_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    call_sid: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    stream_sid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patients.id", ondelete="SET NULL"), nullable=True, index=True
    )
    direction: Mapped[str] = mapped_column(String(24), nullable=False, default="inbound")
    from_masked: Mapped[str | None] = mapped_column(String(16), nullable=True)
    to_masked: Mapped[str | None] = mapped_column(String(16), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="initiated", index=True)
    detected_language: Mapped[str | None] = mapped_column(String(8), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
