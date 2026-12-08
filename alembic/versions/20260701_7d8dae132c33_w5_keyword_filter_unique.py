"""W5 keyword_filters unique (group_id, keyword)

Revision ID: 7d8dae132c33
Revises: 9e7a2dc77ae0
Create Date: 2026-07-01

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7d8dae132c33"
down_revision: str | None = "9e7a2dc77ae0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Yangi jadval, ma'lumot yo'q → unique index xavfsiz (dublikat yo'q).
    op.create_index(
        "uq_keyword_filters_grp_kw", "keyword_filters", ["group_id", "keyword"], unique=True
    )


def downgrade() -> None:
    op.drop_index("uq_keyword_filters_grp_kw", table_name="keyword_filters")
