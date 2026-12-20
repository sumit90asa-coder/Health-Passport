"""Add share_grants and share_grant_documents tables."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_share_grants"
down_revision: Union[str, None] = "0004_candidate_readings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "share_grants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("recipient_email", sa.String(length=320), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token"),
    )
    op.create_index("ix_share_grants_patient_id", "share_grants", ["patient_id"])
    op.create_index("ix_share_grants_recipient_email", "share_grants", ["recipient_email"])
    op.create_index("ix_share_grants_token", "share_grants", ["token"])

    op.create_table(
        "share_grant_documents",
        sa.Column("grant_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["grant_id"], ["share_grants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("grant_id", "document_id"),
    )


def downgrade() -> None:
    op.drop_table("share_grant_documents")
    op.drop_index("ix_share_grants_token", table_name="share_grants")
    op.drop_index("ix_share_grants_recipient_email", table_name="share_grants")
    op.drop_index("ix_share_grants_patient_id", table_name="share_grants")
    op.drop_table("share_grants")
