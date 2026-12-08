"""notes blacklist and filter_links

Revision ID: cf9b6bd63a05
Revises: 9ed436e0a31f
Create Date: 2026-07-01 15:45:07.101419

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "cf9b6bd63a05"
down_revision: str | None = "9ed436e0a31f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Yangi jadvallar (create_table xavfsiz). groups (parent) — plain add_column +
    # server_default (batch EMAS, mavjud qatorlar uchun NOT NULL). DB-agnostik.
    op.create_table(
        "blacklist_words",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("word", sa.String(length=128), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_blacklist_words_group_id", "blacklist_words", ["group_id"], unique=False)

    op.create_table(
        "notes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("trigger", sa.String(length=64), nullable=False),
        sa.Column("content", sa.String(length=2000), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notes_group_id", "notes", ["group_id"], unique=False)

    op.add_column(
        "groups",
        sa.Column("filter_links", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("groups", "filter_links")
    op.drop_index("ix_notes_group_id", table_name="notes")
    op.drop_table("notes")
    op.drop_index("ix_blacklist_words_group_id", table_name="blacklist_words")
    op.drop_table("blacklist_words")
