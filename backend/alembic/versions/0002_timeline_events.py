"""Add timeline_events table for Phase 2 personalised medical timeline.

Revision ID: 0002_timeline_events
Revises: 0001_initial_schema
Create Date: 2026-12-20
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_timeline_events"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "timeline_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "patient_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("patients.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_page_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("document_pages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("event_title", sa.String(length=200), nullable=False),
        sa.Column("event_description", sa.Text(), nullable=False),
        sa.Column("clinical_event_date", sa.Date(), nullable=True),
        sa.Column("original_date_text", sa.String(length=120), nullable=True),
        sa.Column("corrected_date", sa.Date(), nullable=True),
        sa.Column("date_type", sa.String(length=40), nullable=False),
        sa.Column("date_confidence", sa.Float(), nullable=False),
        sa.Column("date_review_status", sa.String(length=32), nullable=False),
        sa.Column("is_duplicate_candidate", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "duplicate_of_document_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_timeline_events_patient_id", "timeline_events", ["patient_id"])
    op.create_index("ix_timeline_events_document_id", "timeline_events", ["document_id"])
    op.create_index("ix_timeline_events_source_page_id", "timeline_events", ["source_page_id"])
    op.create_index(
        "ix_timeline_events_patient_date",
        "timeline_events",
        ["patient_id", "clinical_event_date"],
    )
    op.create_index(
        "ix_timeline_events_patient_review",
        "timeline_events",
        ["patient_id", "date_review_status"],
    )
    op.create_index(
        "ix_timeline_events_doc_type",
        "timeline_events",
        ["document_id", "event_type"],
    )


def downgrade() -> None:
    op.drop_table("timeline_events")
