"""user_activity — o'z MAU/WAU/DAU hisoblagichimiz (mavjud tarix bilan to'ldiriladi)

Backfill: join_requests (join / webapp / verified) va users (private, birinchi kun).

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-11-27

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a7b8c9d0e1f2"
down_revision: str | None = "f6a7b8c9d0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _day(col: str) -> str:
    # SQLite'da CAST(x AS DATE) yilni qaytaradi — date() kerak.
    if op.get_bind().dialect.name == "sqlite":
        return f"date({col})"
    return f"CAST({col} AS DATE)"


def upgrade() -> None:
    op.create_table(
        "user_activity",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=12), nullable=False),
        sa.Column("group_id", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("day", "user_id", "kind", "group_id"),
    )
    backfill = [
        (_day("created_at"), "'join'", "group_id", "join_requests", "1=1"),
        (_day("opened_at"), "'webapp'", "group_id", "join_requests", "opened_at IS NOT NULL"),
        (
            _day("resolved_at"),
            "'verified'",
            "group_id",
            "join_requests",
            "status = 'approved' AND resolved_at IS NOT NULL",
        ),
        (_day("created_at"), "'private'", "0", "users", "1=1"),
    ]
    for day, kind, gid, table, where in backfill:
        user = "id" if table == "users" else "user_id"
        op.execute(
            f"INSERT INTO user_activity (day, user_id, kind, group_id) "
            f"SELECT DISTINCT {day}, {user}, {kind}, {gid} FROM {table} WHERE {where}"
        )


def downgrade() -> None:
    op.drop_table("user_activity")
