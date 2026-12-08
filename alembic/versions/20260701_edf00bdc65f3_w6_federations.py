"""W6 federations: federations/fed_chats/fed_admins/fed_bans/fed_subs

Revision ID: edf00bdc65f3
Revises: 7d8dae132c33
Create Date: 2026-07-01

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "edf00bdc65f3"
down_revision: str | None = "7d8dae132c33"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "federations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("owner_user_id", sa.BigInteger(), nullable=False),
        sa.Column("log_chat_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_federations_owner_user_id", "federations", ["owner_user_id"])

    op.create_table(
        "fed_chats",
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("fed_id", sa.String(length=36), nullable=False),
        sa.PrimaryKeyConstraint("chat_id"),
    )
    op.create_index("ix_fed_chats_fed_id", "fed_chats", ["fed_id"])

    op.create_table(
        "fed_admins",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("fed_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("fed_id", "user_id", name="uq_fed_admins"),
    )
    op.create_index("ix_fed_admins_fed_id", "fed_admins", ["fed_id"])
    op.create_index("ix_fed_admins_user_id", "fed_admins", ["user_id"])

    op.create_table(
        "fed_bans",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("fed_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("banned_by", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("fed_id", "user_id", name="uq_fed_bans"),
    )
    op.create_index("ix_fed_bans_fed_id", "fed_bans", ["fed_id"])
    op.create_index("ix_fed_bans_user_id", "fed_bans", ["user_id"])

    op.create_table(
        "fed_subs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("fed_id", sa.String(length=36), nullable=False),
        sa.Column("target_fed_id", sa.String(length=36), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("fed_id", "target_fed_id", name="uq_fed_subs"),
    )
    op.create_index("ix_fed_subs_fed_id", "fed_subs", ["fed_id"])


def downgrade() -> None:
    op.drop_table("fed_subs")
    op.drop_table("fed_bans")
    op.drop_table("fed_admins")
    op.drop_table("fed_chats")
    op.drop_index("ix_federations_owner_user_id", table_name="federations")
    op.drop_table("federations")
