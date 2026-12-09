"""Tasdiqlash qoidalari (pure): HMAC (initData), nonce, timeout. DB/Telegram: infrastructure."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import urllib.parse
from datetime import UTC, datetime
from typing import Protocol

from vectorguard.config import settings


class TimeoutHolder(Protocol):
    @property
    def verify_timeout_min(self) -> int | None: ...


def validate_init_data(init_data: str, bot_token: str | None = None) -> bool:
    """Verify Telegram WebApp initData signature.

    bot_token berilsa aynan shu bilan, aks holda barcha sozlangan tokenlar bo'yicha.
    """
    params = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
    received_hash = params.pop("hash", "")
    if not received_hash:
        return False

    check_string = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))

    tokens = [bot_token] if bot_token else settings.bot_tokens
    matched = False
    for token in tokens:
        secret_key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret_key, check_string.encode(), hashlib.sha256).hexdigest()
        if hmac.compare_digest(expected, received_hash):
            matched = True
            break
    if not matched:
        return False

    # auth_date yangiligi (replay himoyasi). HMAC o'tgandan keyin tekshiramiz, shunda
    # imzosi buzuq initData "eski" emas, "yaroqsiz" deb rad etiladi. 0 = o'chiq.
    max_age = settings.init_data_max_age_sec
    if max_age > 0:
        try:
            auth_date = int(params.get("auth_date", "0"))
        except TypeError, ValueError:
            return False
        if auth_date <= 0 or datetime.now(UTC).timestamp() - auth_date > max_age:
            return False
    return True


def new_nonce() -> str:
    """Bir martalik, taxmin qilib bo'lmaydigan token (43 belgi)."""
    return secrets.token_urlsafe(32)


def effective_timeout_min(group: TimeoutHolder | None) -> int:
    """Guruh sozlamasi (panel/dashboard) ustun, bo'lmasa global VERIFY_TIMEOUT_MIN."""
    if group is not None and group.verify_timeout_min and group.verify_timeout_min > 0:
        return int(group.verify_timeout_min)
    return settings.verify_timeout_min
