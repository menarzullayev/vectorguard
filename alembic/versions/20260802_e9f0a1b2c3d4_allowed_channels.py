"""allowed_channels — kanal oq ro'yxati (antiad/link/lock istisnosi)

Revision ID: e9f0a1b2c3d4
Revises: d8e9f0a1b2c3
Create Date: 2026-08-02

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e9f0a1b2c3d4"
down_revision: str | None = "d8e9f0a1b2c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "allowed_channels",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "chat_id", name="uq_allowed_channels"),
    )
    op.create_index("ix_allowed_channels_group_id", "allowed_channels", ["group_id"])
    op.create_index("ix_allowed_channels_chat_id", "allowed_channels", ["chat_id"])


def downgrade() -> None:
    op.drop_index("ix_allowed_channels_chat_id", table_name="allowed_channels")
    op.drop_index("ix_allowed_channels_group_id", table_name="allowed_channels")
    op.drop_table("allowed_channels")
