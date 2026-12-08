"""W7 admin ux: approved_users + disabled_commands + action_topic_id

Revision ID: 6dbb73bc5b0b
Revises: edf00bdc65f3
Create Date: 2026-07-01

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "6dbb73bc5b0b"
down_revision: str | None = "edf00bdc65f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("groups", sa.Column("action_topic_id", sa.Integer(), nullable=True))

    op.create_table(
        "approved_users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "user_id", name="uq_approved_users"),
    )
    op.create_index("ix_approved_users_group_id", "approved_users", ["group_id"])
    op.create_index("ix_approved_users_user_id", "approved_users", ["user_id"])

    op.create_table(
        "disabled_commands",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("command", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "command", name="uq_disabled_commands"),
    )
    op.create_index("ix_disabled_commands_group_id", "disabled_commands", ["group_id"])


def downgrade() -> None:
    op.drop_table("disabled_commands")
    op.drop_index("ix_approved_users_user_id", table_name="approved_users")
    op.drop_index("ix_approved_users_group_id", table_name="approved_users")
    op.drop_table("approved_users")
    op.drop_column("groups", "action_topic_id")
