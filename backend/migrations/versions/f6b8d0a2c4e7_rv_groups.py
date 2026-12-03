"""rv_groups: the lotes the Blue Team accepts vulns in (D17); vulnerabilities.rv_group_id

Vulns already accepted and still waiting for their RV ID are put into lotes, one per person
and day of acceptance, so every vuln in Aguardando RV belongs to one.

Revision ID: f6b8d0a2c4e7
Revises: e5a7c9b1d3f6
Create Date: 2026-12-03
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f6b8d0a2c4e7"
down_revision: Union[str, None] = "e5a7c9b1d3f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE SEQUENCE rv_group_seq")
    op.create_table(
        "rv_groups",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("number", sa.Integer(), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("exported_at", sa.DateTime(), nullable=True),
        sa.Column("exported_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("export_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "vulnerabilities",
        sa.Column("rv_group_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("rv_groups.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_vulnerabilities_rv_group_id", "vulnerabilities", ["rv_group_id"])
    # Existing accepted vulns waiting for an RV ID: one lote per person and day.
    op.execute("""
        WITH waiting AS (
            SELECT DISTINCT accepted_by, date_trunc('day', accepted_at) AS day,
                   min(accepted_at) OVER (PARTITION BY accepted_by, date_trunc('day', accepted_at)) AS first_at
            FROM vulnerabilities
            WHERE status = 'sent' AND accepted_at IS NOT NULL AND deleted_at IS NULL
        ), numbered AS (
            SELECT DISTINCT accepted_by, day, first_at FROM waiting ORDER BY first_at
        ), made AS (
            INSERT INTO rv_groups (id, number, created_at, created_by)
            SELECT gen_random_uuid(), nextval('rv_group_seq'), first_at, accepted_by
            FROM (SELECT * FROM numbered ORDER BY first_at) n
            RETURNING id, created_by, created_at
        )
        UPDATE vulnerabilities v SET rv_group_id = made.id
        FROM made
        WHERE v.status = 'sent' AND v.accepted_at IS NOT NULL AND v.deleted_at IS NULL
          AND v.accepted_by IS NOT DISTINCT FROM made.created_by
          AND date_trunc('day', v.accepted_at) = date_trunc('day', made.created_at)
    """)


def downgrade() -> None:
    op.drop_index("ix_vulnerabilities_rv_group_id", table_name="vulnerabilities")
    op.drop_column("vulnerabilities", "rv_group_id")
    op.drop_table("rv_groups")
    op.execute("DROP SEQUENCE rv_group_seq")
