"""Add patient account fields, unique patient_code, and user_sessions table."""

from typing import Sequence, Union
import secrets

from alembic import op
import sqlalchemy as sa

revision: str = "0007_patient_auth_sessions"
down_revision: Union[str, None] = "0006_share_grants"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _make_code() -> str:
    return "HP-" + "".join(secrets.choice(_ALPHABET) for _ in range(6))


def upgrade() -> None:
    op.add_column("patients", sa.Column("patient_code", sa.String(length=24), nullable=True))
    op.add_column("patients", sa.Column("password_hash", sa.String(length=255), nullable=True))
    op.add_column("patients", sa.Column("date_of_birth", sa.String(length=32), nullable=True))
    op.add_column("patients", sa.Column("phone", sa.String(length=40), nullable=True))
    op.add_column("patients", sa.Column("blood_group", sa.String(length=16), nullable=True))
    op.add_column("patients", sa.Column("allergies", sa.Text(), nullable=True))
    op.add_column("patients", sa.Column("emergency_contact", sa.String(length=200), nullable=True))

    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id FROM patients")).fetchall()
    used: set[str] = set()
    for (row_id,) in rows:
        code = _make_code()
        while code in used:
            code = _make_code()
        used.add(code)
        conn.execute(
            sa.text("UPDATE patients SET patient_code = :code WHERE id = :id"),
            {"code": code, "id": row_id},
        )

    with op.batch_alter_table("patients") as batch_op:
        batch_op.alter_column("patient_code", existing_type=sa.String(length=24), nullable=False)
        batch_op.create_unique_constraint("uq_patients_patient_code", ["patient_code"])
        batch_op.create_index("ix_patients_patient_code", ["patient_code"])

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_user_sessions_patient_id", "user_sessions", ["patient_id"])
    op.create_index("ix_user_sessions_token_hash", "user_sessions", ["token_hash"])


def downgrade() -> None:
    op.drop_index("ix_user_sessions_token_hash", table_name="user_sessions")
    op.drop_index("ix_user_sessions_patient_id", table_name="user_sessions")
    op.drop_table("user_sessions")

    with op.batch_alter_table("patients") as batch_op:
        batch_op.drop_index("ix_patients_patient_code")
        batch_op.drop_constraint("uq_patients_patient_code", type_="unique")

    op.drop_column("patients", "emergency_contact")
    op.drop_column("patients", "allergies")
    op.drop_column("patients", "blood_group")
    op.drop_column("patients", "phone")
    op.drop_column("patients", "date_of_birth")
    op.drop_column("patients", "password_hash")
    op.drop_column("patients", "patient_code")
