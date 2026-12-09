"""clone_bots.token — shifrlash (at-rest) + ustunni kengaytirish

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-11-15

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c3d4e5f6a7b8"
down_revision: str | None = "b2c3d4e5f6a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("clone_bots") as b:
        b.alter_column("token", type_=sa.String(length=255))
    # mavjud plaintext tokenlarni shifrlash
    from vectorguard.shared.infrastructure.core.crypto import encrypt_secret, is_encrypted

    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT bot_id, token FROM clone_bots")).fetchall()
    for bot_id, token in rows:
        if token and not is_encrypted(token):
            conn.execute(
                sa.text("UPDATE clone_bots SET token = :t WHERE bot_id = :b"),
                {"t": encrypt_secret(token), "b": bot_id},
            )


def downgrade() -> None:
    from vectorguard.shared.infrastructure.core.crypto import decrypt_secret

    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT bot_id, token FROM clone_bots")).fetchall()
    for bot_id, token in rows:
        conn.execute(
            sa.text("UPDATE clone_bots SET token = :t WHERE bot_id = :b"),
            {"t": decrypt_secret(token), "b": bot_id},
        )
    with op.batch_alter_table("clone_bots") as b:
        b.alter_column("token", type_=sa.String(length=64))
