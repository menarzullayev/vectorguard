"""W8 monetization: groups.tier + tier_until

Revision ID: f249123a7499
Revises: 6dbb73bc5b0b
Create Date: 2026-07-01

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f249123a7499"
down_revision: str | None = "6dbb73bc5b0b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "groups",
        sa.Column("tier", sa.String(length=12), nullable=False, server_default="free"),
    )
    op.add_column("groups", sa.Column("tier_until", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("groups", "tier_until")
    op.drop_column("groups", "tier")
