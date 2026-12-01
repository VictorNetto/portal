"""Notifications: report.send_failed is gone (a failed email is now email.failed, for admins)

Revision ID: d4f6a8c0e2b4
Revises: c3e5a7b9d1f2
Create Date: 2026-12-01
"""
from typing import Sequence, Union

from alembic import op

revision: str = "d4f6a8c0e2b4"
down_revision: Union[str, None] = "c3e5a7b9d1f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DELETE FROM notifications WHERE kind = 'report.send_failed'")


def downgrade() -> None:
    pass  # the removed notices are not brought back
