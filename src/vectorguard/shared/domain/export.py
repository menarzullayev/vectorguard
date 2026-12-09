"""GDPR eksport: sxema versiyasi, yorliqlar (uz/ru/en), vaqt formati (pure)."""

from __future__ import annotations

from datetime import UTC, datetime

SCHEMA_VERSION = "1.0"

_LABELS: dict[str, dict[str, str]] = {
    "title": {
        "uz": "VectorGuard — ma'lumot eksporti xulosasi",
        "ru": "VectorGuard — сводка выгрузки данных",
        "en": "VectorGuard — data export summary",
    },
    "generated": {"uz": "Yaratildi", "ru": "Создано", "en": "Generated"},
    "account": {"uz": "Hisob", "ru": "Аккаунт", "en": "Account"},
    "lang": {"uz": "til", "ru": "язык", "en": "language"},
    "created": {"uz": "yaratilgan", "ru": "создан", "en": "created"},
    "join": {"uz": "Qo'shilish so'rovlari", "ru": "Заявки на вступление", "en": "Join requests"},
    "warn_recv": {
        "uz": "Olingan ogohlantirishlar",
        "ru": "Полученные предупреждения",
        "en": "Warnings received",
    },
    "warn_iss": {
        "uz": "Berilgan ogohlantirishlar",
        "ru": "Выданные предупреждения",
        "en": "Warnings issued",
    },
    "active": {"uz": "faol", "ru": "активн.", "en": "active"},
    "approvals": {
        "uz": "Oq ro'yxatdagi guruhlar",
        "ru": "Группы в белом списке",
        "en": "Whitelisted in groups",
    },
    "feds_own": {
        "uz": "Egalik qilinadigan federatsiyalar",
        "ru": "Ваши федерации",
        "en": "Federations owned",
    },
    "fed_admin": {"uz": "Fed-admin rollari", "ru": "Роли fed-админа", "en": "Fed-admin roles"},
    "fban_recv": {
        "uz": "Olingan fed-banlar",
        "ru": "Полученные fed-баны",
        "en": "Fed-bans received",
    },
    "fban_iss": {"uz": "Berilgan fed-banlar", "ru": "Выданные fed-баны", "en": "Fed-bans issued"},
    "modlog": {
        "uz": "Moderatsiya jurnali yozuvlari",
        "ru": "Записи журнала модерации",
        "en": "Moderation-log entries",
    },
    "groups": {
        "uz": "Bot qo'shilgan guruhlar",
        "ru": "Группы, куда вы добавили бота",
        "en": "Groups where you added the bot",
    },
    "note": {
        "uz": "To'liq mashina-o'qishbop ma'lumot biriktirilgan JSON'da. "
        "Shaxsiy ma'lumotlaringizni o'chirish uchun /forgetme.",
        "ru": "Полные машиночитаемые данные — в приложенном JSON. "
        "Чтобы удалить персональные данные, выполните /forgetme.",
        "en": "Full machine-readable data is in the attached JSON. "
        "To delete your personal data, run /forgetme.",
    },
}


def lbl(key: str, lang: str) -> str:
    d = _LABELS[key]
    return d.get(lang) or d["en"]


def iso(dt: datetime | None) -> str | None:
    """DateTime → ISO-8601 UTC 'Z'. SQLite naive qiymatni UTC deb qabul qiladi."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
