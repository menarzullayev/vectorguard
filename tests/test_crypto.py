"""At-rest sir shifrlash (klon tokenlari)."""

from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.core.crypto import (
    decrypt_secret,
    encrypt_secret,
    is_encrypted,
)


def test_encrypt_decrypt_roundtrip():
    tok = "123456:AAbot-token-example-abcdef"
    enc = encrypt_secret(tok)
    assert enc.startswith("enc:")
    assert enc != tok
    assert is_encrypted(enc)
    assert decrypt_secret(enc) == tok


def test_decrypt_plaintext_passthrough():
    # Eski (migratsiyagacha) plaintext qiymat shaffof o'qiladi.
    assert decrypt_secret("111222:plain-legacy-token") == "111222:plain-legacy-token"
    assert not is_encrypted("111222:plain-legacy-token")


def test_encrypt_is_nondeterministic_but_decryptable():
    tok = "999:XX"
    a, b = encrypt_secret(tok), encrypt_secret(tok)
    assert a != b  # Fernet IV — har safar boshqa shifrmatn
    assert decrypt_secret(a) == decrypt_secret(b) == tok


async def test_provision_clone_stores_encrypted(session: AsyncSession, monkeypatch):
    """provision_clone DB'ga SHIFRLANGAN token yozadi; registry esa plaintext oladi."""
    from vectorguard.modules.clone.infrastructure import clone
    from vectorguard.shared.infrastructure.db.models import CloneBot

    monkeypatch.setattr(clone.registry, "register_bot", lambda t: AsyncMock(token=t))
    monkeypatch.setattr(clone, "_activate", AsyncMock(return_value=True))

    token = "700700700:AAclone-secret-token-xyz"
    await clone.provision_clone(session, token, owner_user_id=42, username="cl")

    row = await session.get(CloneBot, 700700700)
    assert row is not None
    assert is_encrypted(row.token)  # DB'da shifrlangan
    assert decrypt_secret(row.token) == token  # to'g'ri deshifrlanadi
