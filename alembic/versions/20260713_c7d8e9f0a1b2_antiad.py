"""anti-reklama: groups sozlamalari + spam_samples jadvali

Revision ID: c7d8e9f0a1b2
Revises: a6b7c8d9e0f1
Create Date: 2026-07-13

Diqqat: `groups` — parent jadval (join_requests va b. FK bilan bog'langan).
batch_alter_table ISHLATILMAYDI — SQLite'da u jadvalni qayta yaratadi va
CASCADE bolalarni o'chirib yuboradi. Oddiy add_column (nullable / server_default).
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy import false as sa_false

from alembic import op

revision: str = "c7d8e9f0a1b2"
down_revision: str | None = "a6b7c8d9e0f1"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "groups",
        sa.Column("antiad_enabled", sa.Boolean(), nullable=False, server_default=sa_false()),
    )
    op.add_column("groups", sa.Column("antiad_action", sa.String(length=16), nullable=True))
    op.add_column("groups", sa.Column("antiad_threshold", sa.Integer(), nullable=True))
    op.add_column("groups", sa.Column("antiad_grace_sec", sa.Integer(), nullable=True))

    op.create_table(
        "spam_samples",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=True),
        sa.Column("text", sa.String(length=1000), nullable=False),
        sa.Column("is_spam", sa.Boolean(), nullable=False),
        sa.Column("added_by", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_spam_samples_group_id", "spam_samples", ["group_id"])
    op.create_index("ix_spam_samples_is_spam", "spam_samples", ["is_spam"])


def downgrade() -> None:
    op.drop_index("ix_spam_samples_is_spam", table_name="spam_samples")
    op.drop_index("ix_spam_samples_group_id", table_name="spam_samples")
    op.drop_table("spam_samples")
    op.drop_column("groups", "antiad_grace_sec")
    op.drop_column("groups", "antiad_threshold")
    op.drop_column("groups", "antiad_action")
    op.drop_column("groups", "antiad_enabled")
