"""Notifications become to-dos: resolved when the action they ask for is taken.

Revision ID: b2d4f6a8c0e1
Revises: a1c3e5f7b9d2
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b2d4f6a8c0e1"
down_revision: Union[str, None] = "a1c3e5f7b9d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("notifications", sa.Column("resolved_at", sa.DateTime, nullable=True))
    # The first notices were news, not to-dos: they have nothing left to ask.
    op.execute("UPDATE notifications SET resolved_at = now(), read_at = coalesce(read_at, now())")


def downgrade() -> None:
    op.drop_column("notifications", "resolved_at")
