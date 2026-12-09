"""Anti-reklama — skoring dvigateli, o'rganuvchi model, probe va grace oqimi.

Eng muhim testlar:
  * haqiqiy reklama namunalari chegaradan OSHADI, oddiy suhbat OSHMAYDI
    (noto'g'ri pozitiv = haqiqiy a'zoni jazolash — eng katta xavf);
  * `_message_exists` probe'si — deleteMessage BU ISH UCHUN YAROQSIZ
    (allaqachon o'chirilgan xabarga birinchi chaqiruvda yolg'on ok:true beradi),
    shuning uchun setMessageReaction xato kodlariga tayanamiz;
  * grace oqimi: foydalanuvchi o'zi o'chirsa — JAZO YO'Q.
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import Chat, Message
from aiogram.types import User as TgUser
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.antiad.domain import antiad as engine
from vectorguard.modules.antiad.presentation.handlers import (
    _ad_ctx,
    _add_sample,
    _grace_task,
    _is_new_member,
    _message_exists,
    _pending,
    antiad_cache,
    antiad_scan,
)
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.db.models import Group, JoinRequest, ModLog, SpamSample, Warn

# ── Haqiqiy namunalar (foydalanuvchi bergan) ─────────────────────────────────

AD_SERVICE = """🚀 Zamonaviy sayt va Telegram bot kerakmi?

O'quv markazlari, shaxsiy brendlar va kichik bizneslar uchun zamonaviy yechimlar taklif qilaman.

✅ Responsive (telefon va kompyuterga mos) veb-saytlar
✅ O'quv markazlari uchun professional saytlar
✅ Shaxsiy brend (portfolio) saytlari
✅ O'rta darajadagi Telegram botlar
✅ Admin panel va boshqaruv tizimi
✅ Tezkor, xavfsiz va zamonaviy dizayn

📩 Buyurtma yoki maslahat uchun shaxsiy xabarga yozing."""

AD_SUBS = """🚀 Premium AI obunalar qulay narxlarda!
🔥 O'zbekistonda ChatGPT Plus, Claude Pro, Gemini xizmatlariga 100% kafolatli obuna bo'ling!
✅ Nimaga biz?
⚡️ 5-30 daqiqada tezkor faollashtirish.
💎 Maxsus chegirma: Gemini Pro (18 oy) atigi 120,000 so'm!
👇 Hoziroq kiring va sotib oling: subhub-ai.netlify.app @SupHubAI_Support_Bot"""

CLEAN = [
    "Bugun uchrashuvni soat 3 ga ko'chirsak bo'ladimi? Menda ish chiqib qoldi.",
    "Bu xato haqida o'qidim: https://stackoverflow.com/questions/123 — shu yordam berdi",
    "Yigitlar, kimda Python bo'yicha yaxshi kitob bor? Yangi boshlayapman, maslahat bering.",
    "Docker compose faylini tashladim, ko'rib chiqinglar. Portlarni o'zgartirish kerak.",
]


def _m(**kw) -> Message:
    base = {
        "message_id": 1,
        "date": datetime.now(UTC),
        "chat": Chat(id=-1, type="supergroup"),
        "from_user": TgUser(id=5, is_bot=False, first_name="U"),
    }
    base.update(kw)
    return Message.model_construct(**base)


# ── 1. Skoring dvigateli (sof funksiyalar) ───────────────────────────────────


def test_real_ads_score_above_threshold():
    for ad in (AD_SERVICE, AD_SUBS):
        v = engine.evaluate(ad)
        assert v.score >= engine.DEFAULT_THRESHOLD, f"{v.score}: {v.reasons}"


def test_clean_messages_below_threshold():
    """Noto'g'ri pozitiv — eng katta xavf. Oddiy suhbat hech qachon reklama bo'lmasin."""
    for txt in CLEAN:
        v = engine.evaluate(txt)
        assert v.score < engine.DEFAULT_THRESHOLD, f"{txt[:30]!r} → {v.score}: {v.reasons}"


# Jonli admin log'dan olingan haqiqiy xitoy spam namunalari (avval 0–6 ball olardi).
CN_ADS = [
    "营业中，欢迎咨询 vCq",
    "你的放心，我的用心 QGM",
    "专业，靠谱，值得选择 KvZ",
    "主页全球TG自助 🛒 Tdata+session",
    "出售各种TG账号 联系 @tgshop88 每个10元",
]


def test_chinese_ads_score_above_threshold():
    """CJK/kripto lug'at + CJK kontekst signali — xitoy spamni endi tutadi."""
    for ad in CN_ADS:
        v = engine.evaluate(ad)
        assert v.score >= engine.DEFAULT_THRESHOLD, f"{ad!r} → {v.score}: {v.reasons}"


def test_short_cjk_snippet_not_flagged():
    """Qisqa, tijoratsiz CJK (masalan salom) reklama deb belgilanmasin."""
    for txt in ("你好", "谢谢大家"):
        v = engine.evaluate(txt)
        assert v.score < engine.DEFAULT_THRESHOLD, f"{txt!r} → {v.score}: {v.reasons}"


def test_sale_ad_with_trailing_dollar_is_caught():
    """Jonli guruhda topilgan nuqson: "kodi sotiladi … Narx : 89$" 0 ball olardi.

    Sabab: (a) narx naqshi faqat "$89" ni tanirdi, "89$" ni EMAS — bu esa o'zbek/rus
    Telegram sotuvlarida eng ko'p uchraydigan shakl; (b) "sotiladi" CTA ro'yxatida
    yo'q edi. Endi narx + sotuv fe'li birikmasi kuchli signal beradi.
    """
    ad = (
        "S tars avto bot kodi sotiladi 😋 py + php da qilingan stars bot 🎭 "
        "Narx : 89$ Premium emoji bilan UI qilingan hamma narsa ishlaydi "
        "avto to'lov bor stars, premium olish imkoniyati bor 👤"
    )
    v = engine.evaluate(ad, engine.Meta())
    assert v.score >= 55, f"{v.score}: {v.reasons}"
    assert "sotuv e'loni" in v.reasons


def test_price_patterns():
    """Valyuta raqamdan oldin ham, keyin ham; o'zbek qo'shimchalari ham."""
    for good in (
        "120,000 so'm",
        "1,500,000 so'mdan",
        "690,000 so'mlik",
        "50000 sum",
        "$20",
        "89$",
        "20 usd",
        "1 000 руб",
        "€50",
    ):
        assert engine._PRICE_RE.search(good), good
    # "ming" VALYUTA EMAS — miqdor birligi, oddiy matnda ko'p uchraydi.
    # (Uni valyuta deb qo'shganda forward qilingan yangilik reklama deb belgilangan edi.)
    for bad in ("500 ming odam", "300 ming", "summa 10 ta", "2024 yil"):
        assert not engine._PRICE_RE.search(bad), bad


def test_price_alone_is_not_an_ad():
    """Narx haqida GAPIRISH (savol/muhokama) reklama emas — sotuv fe'li yo'q."""
    for txt in (
        "Bu laptopning narxi qancha bo'ladi? 800$ atrofida deyishdi, arziydimi?",
        "Menimcha 89$ juda qimmat bunaqa bot uchun, ochiq kodli variantlari bepul",
        "Rossiyada bu xizmat 2000 руб turadi, bizda esa ancha arzon",
    ):
        v = engine.evaluate(txt, engine.Meta())
        assert v.score < 55, f"{txt[:40]!r} → {v.score}: {v.reasons}"


def test_short_message_skipped():
    v = engine.evaluate("Salom 🚀🔥✅ chegirma!")  # qisqa: signal bor, lekin tekshirilmaydi
    assert v.score == 0


def test_new_member_raises_score():
    base = engine.evaluate(AD_SERVICE, engine.Meta())
    newbie = engine.evaluate(AD_SERVICE, engine.Meta(is_new_member=True))
    assert newbie.score > base.score


def test_reasons_are_explained():
    v = engine.evaluate(AD_SUBS, engine.Meta(links=1, mentions=1))
    assert v.reasons and any("CTA" in r for r in v.reasons)


def test_score_capped_at_100():
    v = engine.evaluate(
        AD_SUBS,
        engine.Meta(links=9, mentions=9, forwarded=True, has_keyboard=True, is_new_member=True),
    )
    assert v.score == 100


# ── 2. O'rganuvchi model ─────────────────────────────────────────────────────


def test_train_returns_none_when_too_few_samples():
    assert engine.train([(AD_SERVICE, True), (CLEAN[0], False)]) is None


def _trained() -> engine.AdModel:
    samples: list[tuple[str, bool]] = [
        (AD_SERVICE, True),
        (AD_SUBS, True),
        (AD_SERVICE.replace("sayt", "veb"), True),
        (AD_SUBS.replace("Gemini", "Claude"), True),
        ("🔥 Chegirma! Kurslarga yozilish ochiq, narxi 500,000 so'm, yozing!", True),
        *[(c, False) for c in CLEAN],
    ]
    model = engine.train(samples)
    assert model is not None
    return model


def test_model_trains_with_enough_samples():
    assert _trained() is not None


def test_similarity_catches_copypaste_ad():
    """Ko'chirma-reklama (guruhdan guruhga bir xil matn) — o'xshashlik ushlaydi."""
    model = _trained()
    assert model.max_similarity(AD_SERVICE) > 0.8


def test_bayes_separates_ad_from_clean():
    model = _trained()
    assert model.prob_spam(AD_SUBS) > model.prob_spam(CLEAN[0])


def test_model_does_not_break_clean_messages():
    """Model qo'shilgach ham toza xabar chegaradan oshmasligi kerak."""
    model = _trained()
    for txt in CLEAN:
        v = engine.evaluate(txt, engine.Meta(), model)
        assert v.score < engine.DEFAULT_THRESHOLD, f"{txt[:30]!r} → {v.score}"


# ── 3. "Xabar hali turibdimi?" probe'si ──────────────────────────────────────


def _bad_request(msg: str) -> TelegramBadRequest:
    return TelegramBadRequest(method=AsyncMock(), message=msg)


async def test_probe_deleted_message_returns_false():
    bot = AsyncMock()
    bot.set_message_reaction = AsyncMock(
        side_effect=_bad_request("Bad Request: MESSAGE_ID_INVALID")
    )
    assert await _message_exists(bot, -1, 1) is False


async def test_probe_existing_message_returns_true():
    """Mavjud xabarda Telegram REACTION_EMPTY beradi — ya'ni xabar BOR."""
    bot = AsyncMock()
    bot.set_message_reaction = AsyncMock(side_effect=_bad_request("Bad Request: REACTION_EMPTY"))
    assert await _message_exists(bot, -1, 1) is True


async def test_probe_unknown_error_returns_none_failsafe():
    """Noaniq xato → None → jazolamaymiz (fail-safe)."""
    bot = AsyncMock()
    bot.set_message_reaction = AsyncMock(
        side_effect=_bad_request("Bad Request: CHAT_ADMIN_REQUIRED")
    )
    assert await _message_exists(bot, -1, 1) is None


async def test_probe_network_error_returns_none():
    bot = AsyncMock()
    bot.set_message_reaction = AsyncMock(side_effect=OSError("tarmoq"))
    assert await _message_exists(bot, -1, 1) is None


# ── 4. Skaner ────────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _clear_caches():
    antiad_cache._cache.clear()
    admin_cache._cache.clear()
    _pending.clear()  # testlar orasida oqmasin (grace kutayotgan xabarlar)
    _ad_ctx.clear()  # tugma konteksti ham
    yield
    antiad_cache._cache.clear()
    admin_cache._cache.clear()
    _pending.clear()
    _ad_ctx.clear()


async def _enable(session: AsyncSession, chat_id: int = -1, **kw) -> Group:
    g = Group(id=chat_id, title="T", antiad_enabled=True, **kw)
    session.add(g)
    await session.commit()
    return g


async def test_scan_skips_when_disabled(session: AsyncSession):
    session.add(Group(id=-1, title="T", antiad_enabled=False))
    await session.commit()
    with pytest.raises(SkipHandler):
        await antiad_scan(_m(text=AD_SERVICE), AsyncMock(), session)


def _bot(admin_ids: list[int] | None = None) -> AsyncMock:
    """Loyihada IKKI xil admin tekshiruvi bor — ikkalasini ham soxtalashtiramiz:
    * admin_cache.is_admin  → bot.get_chat_administrators()   (skaner, /spam nishoni)
    * moderation._is_admin  → bot.get_chat_member()           (_guard, buyruqlar)
    """
    ids = set(admin_ids or [])
    bot = AsyncMock()
    bot.id = 111222333

    admins = []
    for uid in ids:
        a = AsyncMock()
        a.user = TgUser(id=uid, is_bot=False, first_name="A")
        admins.append(a)
    bot.get_chat_administrators = AsyncMock(return_value=admins)

    async def _get_chat_member(chat_id: int, user_id: int):
        m = AsyncMock()
        m.status = "administrator" if user_id in ids else "member"
        return m

    bot.get_chat_member = _get_chat_member
    return bot


async def test_scan_skips_clean_message(session: AsyncSession):
    """Toza xabar → SkipHandler → locks/filters ishlashda davom etadi."""
    await _enable(session)
    with pytest.raises(SkipHandler):
        await antiad_scan(_m(text=CLEAN[0]), _bot([]), session)


async def test_scan_skips_admin(session: AsyncSession):
    await _enable(session)
    with pytest.raises(SkipHandler):
        await antiad_scan(_m(text=AD_SERVICE), _bot([5]), session)


async def test_scan_skips_when_admin_lookup_fails(session: AsyncSession):
    """admin_cache API xatosida fail-OPEN (admin deb hisoblaydi) → hech kim jazolanmaydi."""
    await _enable(session)
    bot = AsyncMock()
    bot.get_chat_administrators = AsyncMock(side_effect=Exception("API o'chdi"))
    with pytest.raises(SkipHandler):
        await antiad_scan(_m(text=AD_SERVICE), bot, session)


async def test_scan_skips_commands(session: AsyncSession):
    await _enable(session)
    with pytest.raises(SkipHandler):
        await antiad_scan(_m(text="/antiadstats"), AsyncMock(), session)


async def test_scan_warns_on_ad(session: AsyncSession, monkeypatch: pytest.MonkeyPatch):
    """Reklama topilsa: reply-ogohlantirish + fon vazifasi (darhol o'chirmaydi)."""
    await _enable(session)
    bot = _bot([])

    tasks: list[object] = []

    def _fake_create_task(coro):
        coro.close()  # coro'ni ishga tushirmaymiz (RuntimeWarning bo'lmasin)
        task = AsyncMock()
        task.add_done_callback = lambda cb: None  # handler referens saqlaydi
        tasks.append(task)
        return task

    monkeypatch.setattr(
        "vectorguard.modules.antiad.presentation.handlers.asyncio.create_task", _fake_create_task
    )
    msg = _m(text=AD_SERVICE)
    bot.send_message = AsyncMock(return_value=_m(message_id=0, ephemeral_message_id=9))

    await antiad_scan(msg, bot, session)

    bot.send_message.assert_awaited_once()
    kw = bot.send_message.await_args.kwargs
    # Ogohlantirish EPHEMERAL — faqat muallif (user 5) ko'radi, reklamaga reply.
    assert kw["ephemeral_message_parameters"].receiver_user_id == 5
    assert kw["reply_parameters"].message_id == 1
    assert tasks, "grace vazifasi ochilmadi"
    bot.delete_message.assert_not_called()  # muhlat tugamaguncha o'chirilmaydi


async def test_scan_falls_back_to_public_warning(session: AsyncSession, monkeypatch):
    """Ephemeral rad etilsa — eski oqim: admin tugmalari bilan ochiq ogohlantirish."""
    await _enable(session)
    bot = _bot([])

    def _fake_create_task(coro):
        coro.close()
        task = AsyncMock()
        task.add_done_callback = lambda cb: None
        return task

    monkeypatch.setattr(
        "vectorguard.modules.antiad.presentation.handlers.asyncio.create_task", _fake_create_task
    )
    bot.send_message = AsyncMock(
        side_effect=[Exception("no ephemeral"), Exception("no ephemeral"), _m(message_id=2)]
    )

    await antiad_scan(_m(text=AD_SERVICE), bot, session)

    assert bot.send_message.await_count == 3
    public = bot.send_message.await_args_list[-1].kwargs
    assert "ephemeral_message_parameters" not in public
    cbs = [b.callback_data for row in public["reply_markup"].inline_keyboard for b in row]
    assert cbs == ["aw:s:1", "aw:h:1"]
    bot.delete_message.assert_not_called()


async def test_scan_enforces_when_reply_fails(session: AsyncSession):
    """Ogohlantirish yuborilmasa (bot yozolmaydi) — reklama JIMGINA o'tib ketmasin."""
    await _enable(session)
    bot = _bot([])
    bot.id = 111222333
    msg = _m(text=AD_SERVICE)
    bot.send_message = AsyncMock(side_effect=Exception("yozolmayman"))

    await antiad_scan(msg, bot, session)

    bot.delete_message.assert_awaited_once()  # darhol o'chirildi
    assert len((await session.execute(select(Warn))).scalars().all()) == 1


# ── 4b. Tijorat darvozasi (noto'g'ri pozitivning asosiy himoyasi) ────────────


def test_pure_formatting_never_flagged():
    """Emoji + bullet ro'yxat + link, LEKIN narx/CTA/mention/tugma YO'Q →
    bu changelog yoki pet-loyiha, reklama EMAS. Hech qachon jazolanmasin."""
    changelog = (
        "🚀 v2.4.0 chiqdi!\n\n"
        "✅ Yangi: dark mode\n✅ Yangi: CSV eksport\n✅ Tuzatildi: xotira sizishi\n"
        "✅ Tuzatildi: sekin ishlash\n✅ Yaxshilandi: 2x tez ishga tushish\n"
        "✅ Yangilandi: bog'liqliklar\n\nTo'liq: https://github.com/proj/releases 📋"
    )
    v = engine.evaluate(changelog, engine.Meta(links=1))
    assert v.score <= engine._COMMERCIAL_CAP
    assert v.score < engine.DEFAULT_THRESHOLD


def test_dev_links_not_counted_as_ad_links():
    """GitHub/StackOverflow havolasi reklama linki EMAS."""
    dev = engine._count_links("qara https://github.com/a/b va https://stackoverflow.com/q/1", 2)
    shop = engine._count_links("qara https://mysuperstore.uz/sale", 1)
    assert dev == 0
    assert shop == 1


def test_event_announcement_not_flagged():
    """Hackathon e'loni: narx (sovrin) + CTA + emoji-ro'yxat bor, lekin reklama emas."""
    ev = (
        "🏆 IT Hackathon 2026 — ro'yxatdan o'ting!\n\n"
        "⚡ 48 soat, 3 nominatsiya\n"
        "✅ Sovrin fondi: 100,000,000 so'm\n"
        "✅ Mentorlar: @itpark_uz mutaxassislari\n"
        "✅ Bepul ovqat va joy\n"
        "✅ Sertifikatlar barchaga\n"
        "✅ Eng yaxshi jamoaga ish taklifi\n\n"
        "Ro'yxatdan o'tish: https://hackathon.uz"
    )
    v = engine.evaluate(ev, engine.Meta(links=1, mentions=1))
    assert v.score < engine.DEFAULT_THRESHOLD, f"{v.score}: {v.reasons}"


def test_new_member_alone_does_not_punish():
    """Yangi a'zoning oddiy (tijoratsiz) xabari jarimasiz qolsin."""
    txt = (
        "Salom hammaga! Men yangi qo'shildim, Python o'rganyapman, "
        "yordam bersangiz xursand bo'laman."
    )
    plain = engine.evaluate(txt, engine.Meta())
    newbie = engine.evaluate(txt, engine.Meta(is_new_member=True))
    assert newbie.score == plain.score  # tijorat signali yo'q → jarima yo'q


# ── 5. Grace oqimi ───────────────────────────────────────────────────────────


async def test_grace_forgives_when_user_deleted(session: AsyncSession, monkeypatch):
    """Foydalanuvchi o'zi o'chirgan → jazo YO'Q, warn yozilmaydi."""
    await _enable(session)
    monkeypatch.setattr(
        "vectorguard.modules.antiad.presentation.handlers.async_session_factory",
        lambda: _ctx(session),
    )
    monkeypatch.setattr("vectorguard.modules.antiad.presentation.handlers._FORGIVEN_TTL", 0)
    bot = AsyncMock()
    bot.set_message_reaction = AsyncMock(
        side_effect=_bad_request("Bad Request: MESSAGE_ID_INVALID")
    )
    warn_msg = AsyncMock()
    msg = _m(text=AD_SERVICE)

    await _grace_task(msg, bot, warn_msg, "uz", "warn", 0, "ad:test")

    bot.delete_message.assert_not_called()
    warns = (await session.execute(select(Warn))).scalars().all()
    assert not warns, "o'zi o'chirgan foydalanuvchi jazolandi!"


async def test_grace_enforces_when_message_stays(session: AsyncSession, monkeypatch):
    """Xabar qolgan → o'chiriladi + warn beriladi."""
    await _enable(session)
    monkeypatch.setattr(
        "vectorguard.modules.antiad.presentation.handlers.async_session_factory",
        lambda: _ctx(session),
    )
    bot = AsyncMock()
    bot.id = 111222333
    bot.set_message_reaction = AsyncMock(side_effect=_bad_request("Bad Request: REACTION_EMPTY"))
    msg = _m(text=AD_SERVICE)

    await _grace_task(msg, bot, AsyncMock(), "uz", "warn", 0, "ad:test")

    bot.delete_message.assert_awaited_once()
    warns = (await session.execute(select(Warn))).scalars().all()
    assert len(warns) == 1


async def test_grace_ephemeral_enforce_posts_public_undo(session: AsyncSession, monkeypatch):
    """Ephemeral ogohlantirish: jazodan keyin u o'chiriladi va adminlar uchun OCHIQ
    "jazolandi" xabari "xato edi" tugmasi bilan yuboriladi."""
    from vectorguard.shared.presentation.ephemeral import Notice

    await _enable(session)
    monkeypatch.setattr(
        "vectorguard.modules.antiad.presentation.handlers.async_session_factory",
        lambda: _ctx(session),
    )
    bot = AsyncMock()
    bot.id = 111222333
    bot.set_message_reaction = AsyncMock(side_effect=_bad_request("Bad Request: REACTION_EMPTY"))
    notice = Notice(bot, _m(message_id=0, ephemeral_message_id=9), receiver_id=5)

    await _grace_task(_m(text=AD_SERVICE), bot, notice, "uz", "warn", 0, "ad:test")

    bot.delete_ephemeral_message.assert_awaited_once()
    assert bot.delete_ephemeral_message.await_args.kwargs["ephemeral_message_id"] == 9
    public = bot.send_message.await_args.kwargs
    cbs = [b.callback_data for row in public["reply_markup"].inline_keyboard for b in row]
    assert cbs == ["aw:u:1"]


async def test_grace_failsafe_does_not_punish(session: AsyncSession, monkeypatch):
    """Probe aniqlay olmadi → hech kim jazolanmaydi (fail-safe)."""
    await _enable(session)
    monkeypatch.setattr(
        "vectorguard.modules.antiad.presentation.handlers.async_session_factory",
        lambda: _ctx(session),
    )
    bot = AsyncMock()
    bot.set_message_reaction = AsyncMock(side_effect=OSError("tarmoq"))

    await _grace_task(_m(text=AD_SERVICE), bot, AsyncMock(), "uz", "warn", 0, "ad:test")

    bot.delete_message.assert_not_called()
    assert not (await session.execute(select(Warn))).scalars().all()


class _ctx:
    """`async with async_session_factory() as s` ni test sessiyasiga bog'laydi."""

    def __init__(self, s: AsyncSession) -> None:
        self._s = s

    async def __aenter__(self) -> AsyncSession:
        return self._s

    async def __aexit__(self, *a: object) -> None:
        return None


# ── 6. Yangi a'zo signali ────────────────────────────────────────────────────


async def test_new_member_detected(session: AsyncSession):
    session.add(Group(id=-1, title="T"))
    session.add(
        JoinRequest(
            group_id=-1,
            bot_id=1,
            user_id=5,
            full_name="U",
            query_id="q1",
            nonce="n1",
            created_at=datetime.now(UTC) - timedelta(hours=2),
        )
    )
    await session.commit()
    assert await _is_new_member(session, -1, 5) is True


async def test_old_member_not_new(session: AsyncSession):
    session.add(Group(id=-1, title="T"))
    session.add(
        JoinRequest(
            group_id=-1,
            bot_id=1,
            user_id=5,
            full_name="U",
            query_id="q2",
            nonce="n2",
            created_at=datetime.now(UTC) - timedelta(days=30),
        )
    )
    await session.commit()
    assert await _is_new_member(session, -1, 5) is False


async def test_unknown_user_not_new(session: AsyncSession):
    session.add(Group(id=-1, title="T"))
    await session.commit()
    assert await _is_new_member(session, -1, 999) is False


# ── 7. Kesh modelni namunalardan quradi ──────────────────────────────────────


async def test_cache_builds_model_from_samples(session: AsyncSession):
    await _enable(session)
    for txt, sp in [
        (AD_SERVICE, True),
        (AD_SUBS, True),
        (AD_SERVICE + " x", True),
        (AD_SUBS + " y", True),
        (AD_SERVICE + " z", True),
        *[(c, False) for c in CLEAN],
    ]:
        session.add(SpamSample(group_id=-1, text=txt, is_spam=sp, added_by=1))
    await session.commit()

    cfg = await antiad_cache.get(session, -1)
    assert cfg.model is not None
    assert cfg.threshold == engine.DEFAULT_THRESHOLD
    assert cfg.action == "warn"


async def test_cache_no_model_without_samples(session: AsyncSession):
    await _enable(session)
    cfg = await antiad_cache.get(session, -1)
    assert cfg.model is None  # evristika yolg'iz ishlaydi


# ── 7b. Inline tugmalar (faqat adminlar) ─────────────────────────────────────


def _query(data: str, user_id: int = 5, chat_id: int = -1) -> AsyncMock:
    """CallbackQuery mock — query.message guruhdagi bot ogohlantirishi."""
    q = AsyncMock()
    q.data = data
    q.from_user = TgUser(id=user_id, is_bot=False, first_name="A")
    warn = _m(message_id=100, chat=Chat(id=chat_id, type="supergroup"))
    object.__setattr__(warn, "edit_text", AsyncMock())
    object.__setattr__(warn, "delete", AsyncMock())
    q.message = warn
    return q


def _mkctx(text: str = AD_SERVICE, uid: int = 7) -> object:
    """Tugma konteksti — skaner reklama topganda eslab qoladigan narsa.

    (Yuqoridagi `_ctx` KLASSI bilan chalkashtirmang — u sessiya kontekst-menejeri.)
    """
    from vectorguard.modules.antiad.presentation.handlers import _AdCtx

    c = _AdCtx(text, uid, "Spammer")
    _ad_ctx[(-1, 42)] = c  # (chat_id, reklama xabari id)
    return c


async def test_cb_non_admin_blocked(session: AsyncSession):
    """Admin BO'LMAGAN foydalanuvchi tugmani bosa olmaydi — hech nima o'zgarmaydi."""
    from vectorguard.modules.antiad.presentation.handlers import _ad_ctx, cb_ad_spam

    await _enable(session)
    _mkctx()
    bot = _bot([])  # hech kim admin emas
    q = _query("aw:s:42", user_id=999)

    await cb_ad_spam(q, bot, session)

    bot.delete_message.assert_not_called()
    assert not (await session.execute(select(SpamSample))).scalars().all()
    assert (-1, 42) in _ad_ctx  # kontekst iste'mol qilinmadi
    q.answer.assert_awaited()


async def test_cb_spam_deletes_and_trains(session: AsyncSession):
    """⛔ "Bu reklama" → muhlatni kutmay o'chiradi + spam namunasi + warn."""
    from vectorguard.modules.antiad.presentation.handlers import cb_ad_spam

    await _enable(session)
    c = _mkctx()
    task = AsyncMock()
    task.cancel = lambda: None
    c.task = task
    bot = _bot([5])

    await cb_ad_spam(_query("aw:s:42", user_id=5), bot, session)

    bot.delete_message.assert_awaited_once_with(-1, 42)
    samples = (await session.execute(select(SpamSample))).scalars().all()
    assert len(samples) == 1 and samples[0].is_spam is True
    assert len((await session.execute(select(Warn))).scalars().all()) == 1


async def test_cb_ham_keeps_message_and_trains(session: AsyncSession):
    """✅ "Reklama emas" → xabar QOLADI, jazo YO'Q, ham namunasi saqlanadi."""
    from vectorguard.modules.antiad.presentation.handlers import cb_ad_ham

    await _enable(session)
    c = _mkctx()
    cancelled = []
    task = AsyncMock()
    task.cancel = lambda: cancelled.append(1)
    c.task = task
    bot = _bot([5])

    await cb_ad_ham(_query("aw:h:42", user_id=5), bot, session)

    assert cancelled, "grace vazifasi bekor qilinmadi → xabar baribir o'chib ketardi"
    bot.delete_message.assert_not_called()
    samples = (await session.execute(select(SpamSample))).scalars().all()
    assert len(samples) == 1 and samples[0].is_spam is False
    assert not (await session.execute(select(Warn))).scalars().all()  # JAZO YO'Q


async def test_cb_undo_revokes_only_latest_warn(session: AsyncSession):
    """↩️ "Xato edi" → FAQAT eng oxirgi ad-warn bekor qilinadi.

    Bitta xato pozitiv foydalanuvchining OLDINGI (asosli) ogohlantirishlarini
    yuvib yubormasligi kerak — aks holda spamer bitta "xato" bilan butun jazo
    tarixini tozalab olardi.
    """
    from vectorguard.modules.antiad.presentation.handlers import cb_ad_undo

    await _enable(session)
    _mkctx()
    session.add(Warn(group_id=-1, user_id=7, admin_id=0, reason="ad:80: oldingi", active=True))
    session.add(Warn(group_id=-1, user_id=7, admin_id=0, reason="ad:70: shu xabar", active=True))
    await session.commit()
    bot = _bot([5])

    await cb_ad_undo(_query("aw:u:42", user_id=5), bot, session)

    warns = (await session.execute(select(Warn).order_by(Warn.id))).scalars().all()
    assert warns[0].active is True, "oldingi asosli warn ham bekor qilindi!"
    assert warns[1].active is False, "shu xabar uchun warn bekor qilinmadi"
    samples = (await session.execute(select(SpamSample))).scalars().all()
    assert len(samples) == 1 and samples[0].is_spam is False


async def test_fp_feedback_keeps_original_detection_reason(session: AsyncSession):
    """Admin "xato"/"reklama emas" desa ham asl ball va signallar mod_logs'da qoladi
    (FP tahlili uchun) — avval "admin: false positive" bilan ustidan yozilardi."""
    from vectorguard.modules.antiad.presentation.handlers import (
        _AdCtx,
        _remember,
        cb_ad_ham,
        cb_ad_undo,
    )

    await _enable(session)
    bot = _bot([5])
    for data, cb in (("aw:h:42", cb_ad_ham), ("aw:u:43", cb_ad_undo)):
        ad_id = int(data.rsplit(":", 1)[1])
        _remember(-1, ad_id, _AdCtx(AD_SERVICE, 7, "U", reason="ad:71: link, CTA×2"))
        await cb(_query(data, user_id=5), bot, session)

    logs = (await session.execute(select(ModLog).order_by(ModLog.id))).scalars().all()
    assert [r.action for r in logs] == ["ad_dismissed", "ad_undo"]
    assert logs[0].reason == "admin: not ad | ad:71: link, CTA×2"
    assert logs[1].reason == "admin: false positive | ad:71: link, CTA×2"


async def test_cb_expired_context(session: AsyncSession):
    """Bot restart bo'lgach kontekst yo'qoladi → tugma "eskirgan" deydi, buzilmaydi."""
    from vectorguard.modules.antiad.presentation.handlers import _ad_ctx, cb_ad_spam

    await _enable(session)
    _ad_ctx.clear()
    bot = _bot([5])
    q = _query("aw:s:42", user_id=5)

    await cb_ad_spam(q, bot, session)

    bot.delete_message.assert_not_called()
    assert not (await session.execute(select(SpamSample))).scalars().all()


# ── 8. /spam admin-nishon himoyasi ───────────────────────────────────────────


async def test_spam_refuses_admin_target(session: AsyncSession):
    """Admin BOSHQA adminning xabarini reklama deb belgilay olmasin (jimgina
    o'chirish + warn → takrorlanса fellow-admin mute/ban bo'lardi)."""
    await _enable(session)
    bot = _bot([5, 7])  # 5 = /spam yozuvchi admin, 7 = nishon (ham admin)

    target = _m(message_id=9, text=AD_SERVICE, from_user=TgUser(id=7, is_bot=False, first_name="B"))
    msg = _m(message_id=10, text="/spam", reply_to_message=target)
    answer = AsyncMock()
    object.__setattr__(msg, "answer", answer)

    await _add_sample(msg, bot, session, is_spam=True)

    bot.delete_message.assert_not_called()
    assert not (await session.execute(select(SpamSample))).scalars().all()
    assert not (await session.execute(select(Warn))).scalars().all()


async def test_spam_accepts_normal_user_target(session: AsyncSession):
    await _enable(session)
    bot = _bot([5])  # faqat 5 admin; nishon (7) oddiy a'zo
    target = _m(message_id=9, text=AD_SERVICE, from_user=TgUser(id=7, is_bot=False, first_name="B"))
    msg = _m(message_id=10, text="/spam", reply_to_message=target)
    object.__setattr__(msg, "answer", AsyncMock())

    await _add_sample(msg, bot, session, is_spam=True)

    bot.delete_message.assert_awaited_once()
    samples = (await session.execute(select(SpamSample))).scalars().all()
    assert len(samples) == 1 and samples[0].is_spam is True
