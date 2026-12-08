"""W3 blocklist: match_mode/action/reason + groups.blocklist_action

Revision ID: 4da9bddf298a
Revises: 878ef85d7323
Create Date: 2026-07-01

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4da9bddf298a"
down_revision: str | None = "878ef85d7323"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # blacklist_words — plain add_column. match_mode NOT NULL → server_default kerak.
    op.add_column(
        "blacklist_words",
        sa.Column("match_mode", sa.String(length=16), nullable=False, server_default="word"),
    )
    op.add_column("blacklist_words", sa.Column("action", sa.String(length=16), nullable=True))
    op.add_column("blacklist_words", sa.Column("reason", sa.String(length=200), nullable=True))
    op.add_column("groups", sa.Column("blocklist_action", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("groups", "blocklist_action")
    op.drop_column("blacklist_words", "reason")
    op.drop_column("blacklist_words", "action")
    op.drop_column("blacklist_words", "match_mode")
