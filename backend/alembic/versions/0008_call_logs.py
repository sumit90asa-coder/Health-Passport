"""Add minimal call_logs table for Twilio call metadata and status tracking.

Revision ID: 0008_call_logs
Revises: 0007_patient_auth_sessions
Create Date: 2026-12-21
"""

from alembic import op
import sqlalchemy as sa


revision = "0008_call_logs"
down_revision = "0007_patient_auth_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "call_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("call_sid", sa.String(length=64), nullable=False),
        sa.Column("stream_sid", sa.String(length=64), nullable=True),
        sa.Column(
            "patient_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("patients.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("direction", sa.String(length=24), nullable=False, server_default="inbound"),
        sa.Column("from_masked", sa.String(length=16), nullable=True),
        sa.Column("to_masked", sa.String(length=16), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="initiated"),
        sa.Column("detected_language", sa.String(length=8), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("failure_reason", sa.String(length=200), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_call_logs_call_sid", "call_logs", ["call_sid"], unique=True)
    op.create_index("ix_call_logs_patient_id", "call_logs", ["patient_id"])
    op.create_index("ix_call_logs_status", "call_logs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_call_logs_status", table_name="call_logs")
    op.drop_index("ix_call_logs_patient_id", table_name="call_logs")
    op.drop_index("ix_call_logs_call_sid", table_name="call_logs")
    op.drop_table("call_logs")
