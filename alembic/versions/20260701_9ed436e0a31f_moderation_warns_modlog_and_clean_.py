"""moderation warns modlog and clean_service

Revision ID: 9ed436e0a31f
Revises: 48624fa8f203
Create Date: 2026-07-01 15:23:07.899366

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9ed436e0a31f"
down_revision: str | None = "48624fa8f203"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Yangi jadvallar — create_table xavfsiz (FK bolasi yo'q). Indekslar plain
    # op.create_index (batch EMAS). groups (parent) — plain add_column + server_default
    # (mavjud qatorlar uchun; NOT NULL). DB-agnostik (sa.false() → 0/false dialektga qarab).
    op.create_table(
        "mod_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("actor_id", sa.BigInteger(), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=True),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_mod_logs_created_at", "mod_logs", ["created_at"], unique=False)
    op.create_index("ix_mod_logs_group_id", "mod_logs", ["group_id"], unique=False)

    op.create_table(
        "warns",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("admin_id", sa.BigInteger(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_warns_active", "warns", ["active"], unique=False)
    op.create_index("ix_warns_group_id", "warns", ["group_id"], unique=False)
    op.create_index("ix_warns_user_id", "warns", ["user_id"], unique=False)

    op.add_column(
        "groups",
        sa.Column("clean_service", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("groups", "clean_service")
    op.drop_index("ix_warns_user_id", table_name="warns")
    op.drop_index("ix_warns_group_id", table_name="warns")
    op.drop_index("ix_warns_active", table_name="warns")
    op.drop_table("warns")
    op.drop_index("ix_mod_logs_group_id", table_name="mod_logs")
    op.drop_index("ix_mod_logs_created_at", table_name="mod_logs")
    op.drop_table("mod_logs")
