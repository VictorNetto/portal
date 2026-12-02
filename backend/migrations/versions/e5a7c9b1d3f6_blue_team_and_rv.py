"""Names: the defense team is the Blue Team (role blue_team) and the RVS is the RV
(Registro de Vulnerabilidade): column rv_id, key scope rv:write, notice blue_team.new_vulns

Revision ID: e5a7c9b1d3f6
Revises: d4f6a8c0e2b4
Create Date: 2026-12-01
"""
from typing import Sequence, Union

from alembic import op

revision: str = "e5a7c9b1d3f6"
down_revision: Union[str, None] = "d4f6a8c0e2b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE user_role RENAME VALUE 'defense' TO 'blue_team'")
    op.execute("ALTER TABLE vulnerabilities RENAME COLUMN rvs_id TO rv_id")
    op.execute("ALTER INDEX uq_vulnerabilities_rvs_id RENAME TO uq_vulnerabilities_rv_id")
    op.execute("UPDATE api_keys SET scopes = array_replace(scopes, 'rvs:write', 'rv:write')")
    op.execute("UPDATE notifications SET kind = 'blue_team.new_vulns' WHERE kind = 'defense.new_vulns'")


def downgrade() -> None:
    op.execute("UPDATE notifications SET kind = 'defense.new_vulns' WHERE kind = 'blue_team.new_vulns'")
    op.execute("UPDATE api_keys SET scopes = array_replace(scopes, 'rv:write', 'rvs:write')")
    op.execute("ALTER INDEX uq_vulnerabilities_rv_id RENAME TO uq_vulnerabilities_rvs_id")
    op.execute("ALTER TABLE vulnerabilities RENAME COLUMN rv_id TO rvs_id")
    op.execute("ALTER TYPE user_role RENAME VALUE 'blue_team' TO 'defense'")
