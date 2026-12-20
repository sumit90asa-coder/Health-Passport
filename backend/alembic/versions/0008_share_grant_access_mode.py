"""Add access_mode and nullable recipient_email on share_grants."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0008_share_grant_access_mode"
down_revision: Union[str, None] = "0007_patient_auth_sessions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("share_grants") as batch_op:
        batch_op.add_column(
            sa.Column("access_mode", sa.String(length=20), nullable=False, server_default="restricted")
        )
        batch_op.alter_column("recipient_email", existing_type=sa.String(length=320), nullable=True)


def downgrade() -> None:
    with op.batch_alter_table("share_grants") as batch_op:
        batch_op.alter_column("recipient_email", existing_type=sa.String(length=320), nullable=False)
        batch_op.drop_column("access_mode")
