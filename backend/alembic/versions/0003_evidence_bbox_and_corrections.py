"""Add bounding_box, extraction_engine, and manual correction audit fields to extracted_facts.

Revision ID: 0003_bbox_corrections
Revises: 0002_timeline_events
Create Date: 2026-12-20
"""

from alembic import op
import sqlalchemy as sa

revision = "0003_bbox_corrections"
down_revision = "0002_timeline_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("extracted_facts", sa.Column("bounding_box", sa.JSON(), nullable=True))
    op.add_column(
        "extracted_facts",
        sa.Column(
            "extraction_engine",
            sa.String(length=50),
            nullable=False,
            server_default="embedded_pdf",
        ),
    )
    op.add_column("extracted_facts", sa.Column("corrected_value", sa.Text(), nullable=True))
    op.add_column("extracted_facts", sa.Column("corrected_by", sa.String(length=200), nullable=True))
    op.add_column(
        "extracted_facts",
        sa.Column("corrected_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "extracted_facts",
        sa.Column("correction_history", sa.JSON(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("extracted_facts", "correction_history")
    op.drop_column("extracted_facts", "corrected_at")
    op.drop_column("extracted_facts", "corrected_by")
    op.drop_column("extracted_facts", "corrected_value")
    op.drop_column("extracted_facts", "extraction_engine")
    op.drop_column("extracted_facts", "bounding_box")
