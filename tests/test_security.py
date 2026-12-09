"""Xavfsizlik qatlamlari: HMAC (initData), nonce, rate-limit."""

from tests.conftest import TEST_BOT_TOKEN, make_init_data
from vectorguard.modules.verification.application.verification import new_nonce, validate_init_data
from vectorguard.modules.verification.infrastructure.verification import rate_limit_ok

OTHER_TOKEN = "999888777:AAother-bot-token-completely-different"


# ── HMAC (validate_init_data) ────────────────────────────────────────────────


def test_valid_init_data_passes():
    init = make_init_data(TEST_BOT_TOKEN)
    assert validate_init_data(init, bot_token=TEST_BOT_TOKEN) is True


def test_tampered_hash_fails():
    init = make_init_data(TEST_BOT_TOKEN)
    tampered = init.replace(init[-8:], "deadbeef")
    assert validate_init_data(tampered, bot_token=TEST_BOT_TOKEN) is False


def test_wrong_token_fails():
    init = make_init_data(TEST_BOT_TOKEN)
    assert validate_init_data(init, bot_token=OTHER_TOKEN) is False


def test_missing_hash_fails():
    assert validate_init_data("user=%7B%7D&auth_date=1700000000", bot_token=TEST_BOT_TOKEN) is False


# ── auth_date yangiligi (replay himoyasi) ────────────────────────────────────


def test_stale_auth_date_fails():
    # To'g'ri HMAC, lekin auth_date juda eski (2023) → replay sifatida rad etiladi.
    init = make_init_data(TEST_BOT_TOKEN, auth_date="1700000000")
    assert validate_init_data(init, bot_token=TEST_BOT_TOKEN) is False


def test_fresh_auth_date_passes():
    # auth_date default = hozir (make_init_data) → o'tadi.
    init = make_init_data(TEST_BOT_TOKEN)
    assert validate_init_data(init, bot_token=TEST_BOT_TOKEN) is True


def test_nonnumeric_auth_date_fails():
    init = make_init_data(TEST_BOT_TOKEN, auth_date="not-a-number")
    assert validate_init_data(init, bot_token=TEST_BOT_TOKEN) is False


def test_empty_init_data_fails():
    assert validate_init_data("", bot_token=TEST_BOT_TOKEN) is False


# ── Nonce ─────────────────────────────────────────────────────────────────────


def test_nonce_length():
    assert len(new_nonce()) == 43  # secrets.token_urlsafe(32)


def test_nonce_unique():
    nonces = {new_nonce() for _ in range(1000)}
    assert len(nonces) == 1000  # hech qanday takror yo'q


# ── Rate limit (async — in-memory yoki Redis abstraksiya) ────────────────────


async def test_rate_limit_allows_five():
    uid = 424242  # noyob user — boshqa testlarga ta'sir qilmasin
    assert all([await rate_limit_ok(uid) for _ in range(5)])


async def test_rate_limit_blocks_sixth():
    uid = 424243
    for _ in range(5):
        assert await rate_limit_ok(uid) is True
    assert await rate_limit_ok(uid) is False  # 6-urinish bloklanadi


async def test_rate_limit_independent_users():
    assert await rate_limit_ok(700001) is True
    assert await rate_limit_ok(700002) is True  # boshqa user alohida hisoblanadi
