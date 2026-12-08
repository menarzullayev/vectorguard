"""W5 rich content: goodbye + clean_welcome + keyword_filters

Revision ID: 9e7a2dc77ae0
Revises: 314950e5b688
Create Date: 2026-07-01

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9e7a2dc77ae0"
down_revision: str | None = "314950e5b688"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("groups", sa.Column("goodbye_text", sa.String(length=1000), nullable=True))
    op.add_column(
        "groups",
        sa.Column("clean_welcome", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "keyword_filters",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("keyword", sa.String(length=128), nullable=False),
        sa.Column("reply", sa.String(length=2000), nullable=False),
        sa.Column("match_mode", sa.String(length=16), server_default="word", nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_keyword_filters_group_id", "keyword_filters", ["group_id"])


def downgrade() -> None:
    op.drop_index("ix_keyword_filters_group_id", table_name="keyword_filters")
    op.drop_table("keyword_filters")
    op.drop_column("groups", "clean_welcome")
    op.drop_column("groups", "goodbye_text")
