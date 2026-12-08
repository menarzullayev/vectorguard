"""W1 per-group warn config

Revision ID: 6b656fbc0e36
Revises: cf9b6bd63a05
Create Date: 2026-07-01 17:37:37.462131

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "6b656fbc0e36"
down_revision: str | None = "cf9b6bd63a05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # plain add_column (batch EMAS — groups parent jadval). Nullable, default kerak emas.
    op.add_column("groups", sa.Column("warn_limit", sa.Integer(), nullable=True))
    op.add_column("groups", sa.Column("warn_action", sa.String(length=16), nullable=True))
    op.add_column("groups", sa.Column("warn_time_min", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("groups", "warn_time_min")
    op.drop_column("groups", "warn_action")
    op.drop_column("groups", "warn_limit")
