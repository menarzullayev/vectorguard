"""W4 captcha mode + antiraid + per-group antiflood

Revision ID: 314950e5b688
Revises: 4da9bddf298a
Create Date: 2026-07-01

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "314950e5b688"
down_revision: str | None = "4da9bddf298a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # groups — plain add_column (batch EMAS, parent jadval).
    op.add_column("groups", sa.Column("captcha_mode", sa.String(length=12), nullable=True))
    op.add_column(
        "groups",
        sa.Column("antiraid_auto", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("groups", sa.Column("flood_max", sa.Integer(), nullable=True))
    op.add_column("groups", sa.Column("flood_window", sa.Integer(), nullable=True))
    op.add_column("groups", sa.Column("flood_mute", sa.Integer(), nullable=True))
    op.add_column("groups", sa.Column("flood_action", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("groups", "flood_action")
    op.drop_column("groups", "flood_mute")
    op.drop_column("groups", "flood_window")
    op.drop_column("groups", "flood_max")
    op.drop_column("groups", "antiraid_auto")
    op.drop_column("groups", "captcha_mode")
