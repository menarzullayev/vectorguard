"""Sirlarni dam olish holatida (at-rest) shifrlash — klon bot tokenlari uchun.

Kalit `webhook_secret`dan olinadi (yangi env kerak emas). Shunday qilib DB zaxirasi
(backup) o'zi tokenlarni OCHIB bera olmaydi — dekript uchun `.env`dagi webhook_secret
ham kerak (`.env` zaxiraga kiritilmaydi, audit E06). `enc:` prefiks eski plaintext
qiymatlarni shaffof o'qishga imkon beradi (migratsiyadan oldin ham ishlaydi).
"""

import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from vectorguard.config import settings

_PREFIX = "enc:"


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    key = base64.urlsafe_b64encode(hashlib.sha256(settings.webhook_secret.encode()).digest())
    return Fernet(key)


def encrypt_secret(plaintext: str) -> str:
    """Matnni shifrlab, `enc:` prefiksli qiymat qaytaradi."""
    return _PREFIX + _fernet().encrypt(plaintext.encode()).decode()


def decrypt_secret(value: str) -> str:
    """`enc:` bo'lsa deshifrlaydi; aks holda (eski plaintext) o'zini qaytaradi."""
    if not value.startswith(_PREFIX):
        return value
    try:
        return _fernet().decrypt(value[len(_PREFIX) :].encode()).decode()
    except InvalidToken as e:
        raise ValueError("secret decrypt failed (webhook_secret changed?)") from e


def is_encrypted(value: str) -> bool:
    return value.startswith(_PREFIX)
