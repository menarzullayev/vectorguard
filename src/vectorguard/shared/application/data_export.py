"""GDPR ma'lumot eksporti (/getdata) — Rose'dan kuchliroq.

Rose faqat raqamli chat_id + JSON beradi. Biz: haqiqiy guruh NOMLARI + to'liq
ISO timestamp'lar + warn id/admin/active + _export metadata bloki + inson
o'qishbop XULOSA. Foydalanuvchiga tegishli BARCHA jadval qamrab olinadi.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.db.models import (
    ApprovedUser,
    FedAdmin,
    FedBan,
    Federation,
    Group,
    JoinRequest,
    ModLog,
    User,
    Warn,
)

SCHEMA_VERSION = "1.0"

# Xulosa yorliqlari (uz/ru/en) — category → label.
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


def _lbl(key: str, lang: str) -> str:
    d = _LABELS[key]
    return d.get(lang) or d["en"]


def _iso(dt: datetime | None) -> str | None:
    """DateTime → ISO-8601 UTC 'Z'. SQLite naive qiymatni UTC deb qabul qiladi."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


async def build_export(
    session: AsyncSession, uid: int, *, name: str, lang: str
) -> tuple[dict[str, Any], str, str]:
    """Foydalanuvchining barcha shaxsiy ma'lumotini (JSON dict, inson-xulosa) qaytaradi."""
    # ── xom qatorlar ─────────────────────────────────────────────────────────
    user = await session.get(User, uid)
    jrs = (
        (
            await session.execute(
                select(JoinRequest)
                .where(JoinRequest.user_id == uid)
                .order_by(JoinRequest.created_at)
            )
        )
        .scalars()
        .all()
    )
    warns_recv = (
        (await session.execute(select(Warn).where(Warn.user_id == uid).order_by(Warn.created_at)))
        .scalars()
        .all()
    )
    warns_iss = (
        (await session.execute(select(Warn).where(Warn.admin_id == uid).order_by(Warn.created_at)))
        .scalars()
        .all()
    )
    approvals = (
        (await session.execute(select(ApprovedUser).where(ApprovedUser.user_id == uid)))
        .scalars()
        .all()
    )
    feds_owned = (
        (await session.execute(select(Federation).where(Federation.owner_user_id == uid)))
        .scalars()
        .all()
    )
    fed_admin = (
        (await session.execute(select(FedAdmin).where(FedAdmin.user_id == uid))).scalars().all()
    )
    fban_recv = (
        (
            await session.execute(
                select(FedBan).where(FedBan.user_id == uid).order_by(FedBan.created_at)
            )
        )
        .scalars()
        .all()
    )
    fban_iss = (
        (
            await session.execute(
                select(FedBan).where(FedBan.banned_by == uid).order_by(FedBan.created_at)
            )
        )
        .scalars()
        .all()
    )
    modlogs = (
        (
            await session.execute(
                select(ModLog)
                .where(or_(ModLog.target_id == uid, ModLog.actor_id == uid))
                .order_by(ModLog.created_at)
            )
        )
        .scalars()
        .all()
    )
    groups_owned = (
        (await session.execute(select(Group).where(Group.owner_user_id == uid))).scalars().all()
    )

    # ── nom yechish (guruh + fed) — Rose'dan farqli, o'qishbop ────────────────
    gids: set[int] = set()
    for jr in jrs:
        gids.add(jr.group_id)
    for w in list(warns_recv) + list(warns_iss):
        gids.add(w.group_id)
    for a in approvals:
        gids.add(a.group_id)
    for m in modlogs:
        gids.add(m.group_id)
    gtitle: dict[int, str] = {}
    if gids:
        rows = (
            await session.execute(select(Group.id, Group.title).where(Group.id.in_(gids)))
        ).all()
        gtitle = dict(rows)

    fids: set[str] = set()
    for fa in fed_admin:
        fids.add(fa.fed_id)
    for fb in list(fban_recv) + list(fban_iss):
        fids.add(fb.fed_id)
    fname: dict[str, str] = {f.id: f.name for f in feds_owned}
    missing_fids = fids - set(fname)
    if missing_fids:
        fed_rows = (
            await session.execute(
                select(Federation.id, Federation.name).where(Federation.id.in_(missing_fids))
            )
        ).all()
        for fid, nm in fed_rows:
            fname[fid] = nm

    def g(gid: int) -> str | None:
        return gtitle.get(gid)

    def f(fid: str) -> str | None:
        return fname.get(fid)

    # ── JSON tuzilma ──────────────────────────────────────────────────────────
    data: dict[str, Any] = {
        "_export": {
            "generated_at": _iso(datetime.now(UTC)),
            "schema_version": SCHEMA_VERSION,
            "subject_user_id": uid,
            "note": (
                "This is everything VectorGuard holds about you. To delete your personal "
                "data, run /forgetme. Moderation and safety records (warnings and "
                "mod-logs where you are the target or acting admin, and federation bans "
                "involving you) are retained as a legitimate-interest safety record."
            ),
        },
        "identity": (
            {
                "user_id": user.id,
                "language": user.language,
                "created_at": _iso(user.created_at),
            }
            if user is not None
            else {"user_id": uid, "language": None, "created_at": None}
        ),
        "join_requests": [
            {
                "id": jr.id,
                "username": jr.username,
                "full_name": jr.full_name,
                "group_id": jr.group_id,
                "group_title": g(jr.group_id),
                "bot_id": jr.bot_id,
                "status": jr.status,
                "slide_ms": jr.slide_ms,
                "created_at": _iso(jr.created_at),
                "resolved_at": _iso(jr.resolved_at),
            }
            for jr in jrs
        ],
        "warnings_received": [
            {
                "id": w.id,
                "group_id": w.group_id,
                "group_title": g(w.group_id),
                "admin_id": w.admin_id,
                "reason": w.reason,
                "active": w.active,
                "created_at": _iso(w.created_at),
            }
            for w in warns_recv
        ],
        "warnings_issued": [
            {
                "id": w.id,
                "group_id": w.group_id,
                "group_title": g(w.group_id),
                "target_user_id": w.user_id,
                "reason": w.reason,
                "active": w.active,
                "created_at": _iso(w.created_at),
            }
            for w in warns_iss
        ],
        "approvals": [
            {"group_id": a.group_id, "group_title": g(a.group_id), "user_id": a.user_id}
            for a in approvals
        ],
        "federations_owned": [
            {
                "fed_id": fd.id,
                "name": fd.name,
                "owner_user_id": fd.owner_user_id,
                "log_chat_id": fd.log_chat_id,
                "created_at": _iso(fd.created_at),
            }
            for fd in feds_owned
        ],
        "fed_admin_roles": [
            {"fed_id": fa.fed_id, "fed_name": f(fa.fed_id), "user_id": fa.user_id}
            for fa in fed_admin
        ],
        "fed_bans_received": [
            {
                "id": fb.id,
                "fed_id": fb.fed_id,
                "fed_name": f(fb.fed_id),
                "reason": fb.reason,
                "banned_by": fb.banned_by,
                "created_at": _iso(fb.created_at),
            }
            for fb in fban_recv
        ],
        "fed_bans_issued": [
            {
                "id": fb.id,
                "fed_id": fb.fed_id,
                "fed_name": f(fb.fed_id),
                "target_user_id": fb.user_id,
                "reason": fb.reason,
                "banned_by": fb.banned_by,
                "created_at": _iso(fb.created_at),
            }
            for fb in fban_iss
        ],
        "mod_logs": [
            {
                "id": m.id,
                "group_id": m.group_id,
                "group_title": g(m.group_id),
                "action": m.action,
                "reason": m.reason,
                "target_id": m.target_id,
                "actor_id": m.actor_id,
                "role": (
                    "both"
                    if (m.target_id == uid and m.actor_id == uid)
                    else "target"
                    if m.target_id == uid
                    else "actor"
                ),
                "created_at": _iso(m.created_at),
            }
            for m in modlogs
        ],
        "groups_with_bot": [
            {
                "group_id": gr.id,
                "group_title": gr.title,
                "owner_user_id": gr.owner_user_id,
                "settings": {
                    "tier": gr.tier,
                    "language": gr.language,
                    "has_welcome": gr.welcome_message is not None,
                    "has_rules": gr.rules_text is not None,
                    "clean_service": gr.clean_service,
                    "filter_links": gr.filter_links,
                    "warn_limit": gr.warn_limit,
                    "warn_action": gr.warn_action,
                },
            }
            for gr in groups_owned
        ],
    }

    # ── inson-o'qishbop xulosa (plain + rich HTML) ────────────────────────────
    from vectorguard.shared.domain.emoji import ce

    active_recv = sum(1 for w in warns_recv if w.active)
    approved_jr = sum(1 for jr in jrs if jr.status == "approved")
    ident = data["identity"]
    gen = data["_export"]["generated_at"]
    title, note = _lbl("title", lang), _lbl("note", lang)
    # (label, value) juftliklari — plain va rich bir manbadan
    items: list[tuple[str, str]] = [
        (
            _lbl("account", lang),
            f"{_lbl('lang', lang)}={ident['language'] or '—'}, "
            f"{_lbl('created', lang)} {ident['created_at'] or '—'}",
        ),
        (_lbl("join", lang), f"{len(jrs)} ({approved_jr} ✓)"),
        (_lbl("warn_recv", lang), f"{len(warns_recv)} ({active_recv} {_lbl('active', lang)})"),
        (_lbl("warn_iss", lang), str(len(warns_iss))),
        (_lbl("approvals", lang), str(len(approvals))),
        (_lbl("feds_own", lang), str(len(feds_owned))),
        (_lbl("fed_admin", lang), str(len(fed_admin))),
        (_lbl("fban_recv", lang), str(len(fban_recv))),
        (_lbl("fban_iss", lang), str(len(fban_iss))),
        (_lbl("modlog", lang), str(len(modlogs))),
        (_lbl("groups", lang), str(len(groups_owned))),
    ]
    plain = "\n".join(
        [
            f"{title} — {name} ({uid})",
            f"{_lbl('generated', lang)}: {gen}",
            "",
            *[f"• {lbl}: {val}" for lbl, val in items],
            "",
            note,
        ]
    )
    # rich HTML — chartup ikon + sarlavha + tartibli ro'yxat (qolgan bo'limlar bilan izchil)
    lis = "".join(f"<li><b>{lbl}:</b> {val}</li>" for lbl, val in items)
    html_summary = (
        f"<h4>{ce('chartup')} {title}</h4><p>{name} ({uid}) — {gen}</p><ul>{lis}</ul><p>{note}</p>"
    )
    return data, plain, html_summary
