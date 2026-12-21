"""merge share_grant_access_mode and call_logs

Revision ID: ab12cf7b409d
Revises: 0008_call_logs, 0008_share_grant_access_mode
Create Date: 2026-12-21 01:16:34.051660
"""

from alembic import op
import sqlalchemy as sa


revision = 'ab12cf7b409d'
down_revision = ('0008_call_logs', '0008_share_grant_access_mode')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
