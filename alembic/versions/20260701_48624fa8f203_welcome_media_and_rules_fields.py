"""welcome media and rules fields

Revision ID: 48624fa8f203
Revises: f2338abb4a42
Create Date: 2026-07-01 14:40:31.362477

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "48624fa8f203"
down_revision: str | None = "f2338abb4a42"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # MUHIM: batch_alter_table EMAS (groups = parent jadval, join_requests FK bolasi;
    # batch recreation bolalarni yo'qotishi mumkin). ADD COLUMN SQLite 3.35+/PG/MySQL'da
    # native — plain add_column xavfsiz va DB-agnostik.
    op.add_column("groups", sa.Column("welcome_media_id", sa.String(length=255), nullable=True))
    op.add_column("groups", sa.Column("welcome_media_type", sa.String(length=16), nullable=True))
    op.add_column("groups", sa.Column("rules_text", sa.String(length=2000), nullable=True))


def downgrade() -> None:
    op.drop_column("groups", "rules_text")
    op.drop_column("groups", "welcome_media_type")
    op.drop_column("groups", "welcome_media_id")
