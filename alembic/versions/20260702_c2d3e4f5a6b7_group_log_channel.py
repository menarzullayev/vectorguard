"""groups.log_chat_id + log_bot_id — mod harakat log kanali

Revision ID: c2d3e4f5a6b7
Revises: b1c2d3e4f5a6
Create Date: 2026-07-02

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c2d3e4f5a6b7"
down_revision: str | None = "b1c2d3e4f5a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # plain add_column (batch EMAS — groups parent jadval, FK cascade xavfi)
    op.add_column("groups", sa.Column("log_chat_id", sa.BigInteger(), nullable=True))
    op.add_column("groups", sa.Column("log_bot_id", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("groups", "log_bot_id")
    op.drop_column("groups", "log_chat_id")
