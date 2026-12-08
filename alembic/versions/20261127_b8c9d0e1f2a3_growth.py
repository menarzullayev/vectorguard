"""growth: source_ref, referal, branding, open captcha (+captcha_msg_id), member_count, reminder

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-11-27

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b8c9d0e1f2a3"
down_revision: str | None = "a7b8c9d0e1f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("groups") as batch:
        batch.add_column(sa.Column("source_ref", sa.String(length=32), nullable=True))
        batch.add_column(sa.Column("referred_by", sa.BigInteger(), nullable=True))
        batch.add_column(
            sa.Column("referral_rewarded", sa.Boolean(), server_default=sa.false(), nullable=False)
        )
        batch.add_column(
            sa.Column("show_branding", sa.Boolean(), server_default=sa.true(), nullable=False)
        )
        batch.add_column(
            sa.Column("open_captcha", sa.Boolean(), server_default=sa.true(), nullable=False)
        )
        batch.add_column(sa.Column("member_count", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("setup_reminded_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_groups_source_ref", "groups", ["source_ref"])
    op.create_index("ix_groups_referred_by", "groups", ["referred_by"])
    with op.batch_alter_table("users") as batch:
        batch.add_column(
            sa.Column("premium_credit_days", sa.Integer(), server_default="0", nullable=False)
        )
    with op.batch_alter_table("join_requests") as batch:
        batch.add_column(sa.Column("captcha_msg_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("join_requests") as batch:
        batch.drop_column("captcha_msg_id")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("premium_credit_days")
    op.drop_index("ix_groups_referred_by", table_name="groups")
    op.drop_index("ix_groups_source_ref", table_name="groups")
    with op.batch_alter_table("groups") as batch:
        for col in (
            "setup_reminded_at",
            "member_count",
            "open_captcha",
            "show_branding",
            "referral_rewarded",
            "referred_by",
            "source_ref",
        ):
            batch.drop_column(col)
