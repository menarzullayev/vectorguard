"""group.verified_tag — tasdiqlangan a'zoga Member Tag (B2)

Revision ID: f1a2b3c4d5e6
Revises: e9f0a1b2c3d4
Create Date: 2026-11-13

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f1a2b3c4d5e6"
down_revision: str | None = "e9f0a1b2c3d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "groups", sa.Column("verified_tag", sa.String(length=16), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("groups", "verified_tag")
