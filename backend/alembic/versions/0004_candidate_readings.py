"""Add candidate_readings JSON column for multi-engine OCR disagreement review.

Revision ID: 0004_candidate_readings
Revises: 0003_bbox_corrections
Create Date: 2026-12-20
"""

from alembic import op
import sqlalchemy as sa

revision = "0004_candidate_readings"
down_revision = "0003_bbox_corrections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "extracted_facts",
        sa.Column("candidate_readings", sa.JSON(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("extracted_facts", "candidate_readings")
