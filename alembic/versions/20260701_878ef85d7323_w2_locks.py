"""W2 locks: per-group lock set + lock_action

Revision ID: 878ef85d7323
Revises: 6b656fbc0e36
Create Date: 2026-07-01

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "878ef85d7323"
down_revision: str | None = "6b656fbc0e36"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Yangi jadval (create_table xavfsiz — parent'ni qayta qurmaydi).
    op.create_table(
        "locks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.Column("lock_type", sa.String(length=24), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_locks_group_id", "locks", ["group_id"])
    # groups.lock_action — plain add_column (batch EMAS, parent jadval). Nullable.
    op.add_column("groups", sa.Column("lock_action", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("groups", "lock_action")
    op.drop_index("ix_locks_group_id", table_name="locks")
    op.drop_table("locks")
