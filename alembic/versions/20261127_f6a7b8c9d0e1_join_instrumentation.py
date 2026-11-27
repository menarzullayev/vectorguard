"""join_requests instrumentation + DM fallback + guard alert

- join_requests.query_id nullable (DM fallback so'rovlarida query_id yo'q)
- join_requests.source (query|dm), opened_at (WebApp ochildi), decline_reason
- ix_join_requests_status_created (timeout sweep + statistika)
- groups.guard_alert_at (owner'ga "botni tayinlang" ogohlantirishi throttle)
- ix_mod_logs_group_created (/modlog + retention)

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-11-27

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f6a7b8c9d0e1"
down_revision: str | None = "e5f6a7b8c9d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("join_requests") as batch:
        batch.alter_column("query_id", existing_type=sa.String(length=64), nullable=True)
        batch.add_column(
            sa.Column("source", sa.String(length=8), server_default="query", nullable=False)
        )
        batch.add_column(sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("decline_reason", sa.String(length=32), nullable=True))
    op.create_index(
        "ix_join_requests_status_created", "join_requests", ["status", "created_at"]
    )
    with op.batch_alter_table("groups") as batch:
        batch.add_column(sa.Column("guard_alert_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_mod_logs_group_created", "mod_logs", ["group_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_mod_logs_group_created", table_name="mod_logs")
    with op.batch_alter_table("groups") as batch:
        batch.drop_column("guard_alert_at")
    op.drop_index("ix_join_requests_status_created", table_name="join_requests")
    op.execute("DELETE FROM join_requests WHERE query_id IS NULL")
    with op.batch_alter_table("join_requests") as batch:
        batch.drop_column("decline_reason")
        batch.drop_column("opened_at")
        batch.drop_column("source")
        batch.alter_column("query_id", existing_type=sa.String(length=64), nullable=False)
