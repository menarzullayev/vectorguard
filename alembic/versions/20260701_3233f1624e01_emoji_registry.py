"""emoji registry: emoji_pack_items + emoji_slots

Revision ID: 3233f1624e01
Revises: f249123a7499
Create Date: 2026-07-01

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3233f1624e01"
down_revision: str | None = "f249123a7499"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "emoji_pack_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("pack", sa.String(length=48), nullable=False),
        sa.Column("emoji_id", sa.String(length=24), nullable=False),
        sa.Column("base", sa.String(length=16), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("pack", "emoji_id", name="uq_emoji_pack_items"),
    )
    op.create_index("ix_emoji_pack_items_pack", "emoji_pack_items", ["pack"])
    op.create_index("ix_emoji_pack_items_emoji_id", "emoji_pack_items", ["emoji_id"])

    op.create_table(
        "emoji_slots",
        sa.Column("slot", sa.String(length=32), nullable=False),
        sa.Column("emoji_id", sa.String(length=24), nullable=False),
        sa.Column("fallback", sa.String(length=16), nullable=False),
        sa.PrimaryKeyConstraint("slot"),
    )


def downgrade() -> None:
    op.drop_table("emoji_slots")
    op.drop_index("ix_emoji_pack_items_emoji_id", table_name="emoji_pack_items")
    op.drop_index("ix_emoji_pack_items_pack", table_name="emoji_pack_items")
    op.drop_table("emoji_pack_items")
