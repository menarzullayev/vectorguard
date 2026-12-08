"""admin module — admin_error + anon_admin per-group toggles

Revision ID: f5a6b7c8d9e0
Revises: e4f5a6b7c8d9
Create Date: 2026-07-02

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f5a6b7c8d9e0"
down_revision: str | None = "e4f5a6b7c8d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Plain add_column (batch EMAS — groups parent jadval, bolalari FK bilan bog'liq).
    op.add_column(
        "groups",
        sa.Column("admin_error", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "groups",
        sa.Column("anon_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("groups", "anon_admin")
    op.drop_column("groups", "admin_error")
