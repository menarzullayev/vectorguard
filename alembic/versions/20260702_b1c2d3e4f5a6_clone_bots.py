"""clone_bots — white-label managed bot klonlari (Bot API 9.6/10.0)

Revision ID: b1c2d3e4f5a6
Revises: 3233f1624e01
Create Date: 2026-07-02

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b1c2d3e4f5a6"
down_revision: str | None = "3233f1624e01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "clone_bots",
        sa.Column("bot_id", sa.BigInteger(), nullable=False),
        sa.Column("owner_user_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=True),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("bot_id"),
    )
    op.create_index("ix_clone_bots_owner_user_id", "clone_bots", ["owner_user_id"])


def downgrade() -> None:
    op.drop_index("ix_clone_bots_owner_user_id", table_name="clone_bots")
    op.drop_table("clone_bots")
