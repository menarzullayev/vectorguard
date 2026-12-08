"""Anti-reklama (anti-ad) — evristik skoring + o'rganuvchi klassifikator.

Sof funksiyalar, DB yo'q (blocklist.py uslubi) → oson test qilinadi.

Ikki qatlam:
  1. EVRISTIKA — reklama xabarining SHAKLI: emoji-bulletlar, linklar, narx,
     CTA fe'llari, uzunlik, forward, tugma, yangi a'zo. Ma'lumot talab qilmaydi,
     birinchi kundan ishlaydi.
  2. O'RGANUVCHI — adminlar /spam va /notspam bilan namuna beradi →
     multinomial Naive Bayes (Laplace tekislash) + Jaccard o'xshashlik
     (ko'chirma-reklama guruhdan guruhga aynan bir xil yuboriladi).

Yakuniy ball 0..100 + `reasons` (nega). Shaffoflik muhim: har harakat log
kanalga sabab bilan tushadi, admin nega o'chganini ko'radi va chegarani
sozlay oladi.

Tashqi bog'liqlik YO'Q (sklearn/LLM kerak emas) — sof Python.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

# Bundan qisqa xabar umuman tekshirilmaydi ("salom", "rahmat", bitta link).
MIN_TEXT_LEN = 25
# Bundan qisqa xabarlarda SHAKL signallari (emoji, ro'yxat, uzunlik) ishlatilmaydi —
# ular qisqa matnda ishonchsiz. Faqat tijorat signallari (link/mention/narx/CTA)
# hisoblanadi va ular YOLG'IZ chegaradan o'tolmaydi: qisqa reklamani faqat
# o'rgatilgan model (o'xshashlik/Bayes) tuta oladi. Ataylab shunday: qisqa xabarda
# noto'g'ri pozitiv xavfi eng yuqori, FN esa arzon (admin /spam bosadi).
FORM_MIN_LEN = 40

# Klassifikator ishga tushishi uchun minimal namuna (kam ma'lumot → ishonchsiz).
MIN_SPAM_SAMPLES = 5
MIN_HAM_SAMPLES = 3

DEFAULT_THRESHOLD = 65
DEFAULT_GRACE_SEC = 10
ACTIONS = ("delete", "warn", "mute", "ban", "kick")

# Emoji (keng diapazon: piktogrammalar, belgilar, bayroqlar, dingbatlar).
_EMOJI_RE = re.compile(
    "["
    "\U0001f000-\U0001faff"  # piktogrammalar, emotikonlar, transport, ob'ektlar
    "\U00002600-\U000027bf"  # turli belgilar + dingbatlar (✅ ⚡ ✨ ❌)
    "\U00002b00-\U00002bff"  # strelkalar/yulduzlar (⭐)
    "\U0001f1e6-\U0001f1ff"  # bayroqlar
    "\U00002190-\U000021ff"  # strelkalar
    "]"
)

# Havola (entity bo'lmasa ham — oddiy matnda yozilgan domen).
_URL_RE = re.compile(
    r"(?i)\b(?:https?://|www\.|t\.me/|telegra\.ph/)\S+|\b[\w-]+\.(?:uz|com|net|org|ru|io|app|me|dev)\b"
)
_MENTION_RE = re.compile(r"@[A-Za-z][\w]{3,}")

# Dasturchilar guruhida normal ulashiladigan hostlar — bular "reklama linki" EMAS.
# (GitHub loyihasini ulashish reklamaga o'xshab ketardi — eng ko'p noto'g'ri pozitiv.)
_DEV_HOSTS = (
    "github.com",
    "gitlab.com",
    "bitbucket.org",
    "stackoverflow.com",
    "stackexchange.com",
    "developer.mozilla.org",
    "docs.python.org",
    "pypi.org",
    "npmjs.com",
    "arxiv.org",
    "wikipedia.org",
    "kaggle.com",
    "huggingface.co",
    "codepen.io",
    "replit.com",
    "core.telegram.org",
    "docs.aiogram.dev",
    "youtube.com/watch",
    "youtu.be",
)

# Tadbir/jamoat e'lonlari — hackathon, meetup, konferensiya. Ularda ham narx (sovrin),
# ham CTA (ro'yxatdan o'ting), ham emoji-ro'yxat bo'ladi, lekin bu REKLAMA EMAS.
_EVENT_WORDS = (
    "hackathon",
    "xakaton",
    "meetup",
    "митап",
    "konferensiya",
    "конференци",
    "conference",
    "seminar",
    "семинар",
    "webinar",
    "вебинар",
    "pycon",
    "devfest",
    "sovrin fondi",
    "sovrin jamg'armasi",
    "призовой фонд",
    "prize pool",
    "ochiq dars",
    "tadbir",
)

# Tijorat signali — bularsiz xabar shunchaki "chiroyli formatlangan" bo'ladi
# (changelog, pet-loyiha, kitob ro'yxati), va HECH QACHON jazolanmasligi kerak.
_COMMERCIAL_CAP = 40

# Narx. Valyuta raqamdan OLDIN ham, KEYIN ham kelishi mumkin:
#   "$20" · "89$" · "20 usd" · "120,000 so'm" · "50000 sum" · "1 000 руб" · "300 ming"
# ("89$" ko'rinishi o'zbek/rus Telegram sotuvlarida eng ko'p uchraydigan shakl —
#  faqat "$89" ni qidirgan eski naqsh uni butunlay o'tkazib yuborardi.)
# DIQQAT: "ming"/"mln" bu yerda YO'Q — ular valyuta emas, MIQDOR birligi va oddiy
# matnda juda ko'p uchraydi ("500 ming odam qatnashdi"). Qo'shilganda forward
# qilingan yangilik maqolasi reklama deb belgilandi (jonli sinovda ushlandi).
#
# Chegaralar har alternativada ALOHIDA: `so'm\w*` o'zbek qo'shimchalarini oladi
# ("so'mdan", "so'mlik"), lekin `sum\b` shart — aks holda "summa" so'ziga tushardi.
_CUR = (
    r"so['’ʻ`]?m\w*|sum\b|usd\b|eur\b|rub\w*|руб\w*|dollar\w*|доллар\w*"
    # kripto + xitoy valyutasi (spam fermalari narxni shunday yozadi: "10元", "0.5 USDT")
    r"|usdt\w*|trx\b|ton\b|btc\b|eth\b|rmb\w*|cny\b|元|块|¥|泰达币"
)
_PRICE_RE = re.compile(
    r"(?i)(?:"
    r"[$€₽₴¥]\s?\d[\d\s.,]*"  # $20, €50, ¥100
    r"|\d[\d\s.,]*\s?[$€₽₴¥]"  # 89$, 1 500 €, 100¥
    rf"|\d[\d\s.,]*\s*(?:{_CUR})"  # 120,000 so'mdan / 20 usd / 10元 / 0.5 usdt
    r")"
)

# CJK (xitoy/yapon/koreys) belgilar — o'zbek/rus matematika hamjamiyatida tijorat CJK
# matni deyarli har doim spam (Tdata/account-sotuv fermalari). Kuchli kontekstual signal.
_CJK_RE = re.compile(r"[一-鿿㐀-䶿぀-ヿ가-힯]")


def too_short(text: str) -> bool:
    """Baholashga arzimas darajada qisqami. CJK matn axborotga zich bo'lgani uchun
    4+ CJK belgili qisqa xabar QISQA hisoblanmaydi (spam fermalari qisqa yozadi)."""
    return len(text) < MIN_TEXT_LEN and len(_CJK_RE.findall(text)) < 4


# Sotuv fe'llari — "men buni SOTAMAN". Savol beruvchi ("narxi qancha?") bunday yozmaydi.
_SALE_WORDS = (
    "sotiladi",
    "sotaman",
    "sotuvda",
    "sotib olaman",
    "sotmoqchiman",
    "sotamiz",
    "продам",
    "продается",
    "продаётся",
    "продаю",
    "for sale",
    "selling",
    # xitoy sotuv/akkaunt-ferma atamalari
    "出售",
    "代售",
    "售卖",
    "收号",
    "账号",
    "帐号",
    "tdata",
)

# CTA — harakatga chaqiruv (reklama deyarli doim biror harakatga chaqiradi).
_CTA_WORDS = (
    # uz
    "buyurtma",
    "chegirma",
    "aksiya",
    "obuna",
    "sotib ol",
    "xarid qil",
    "yozing",
    "murojaat",
    "bog'lan",
    "boglan",
    "maslahat uchun",
    "taklif qilaman",
    "kafolat",
    "ro'yxatdan o't",
    "royxatdan ot",
    "hoziroq",
    "arzon narx",
    "narxlar",
    "xizmat ko'rsat",
    "xizmat korsat",
    "shaxsiy xabarga",
    *_SALE_WORDS,
    # ru
    "скидк",
    "подписк",
    "заказ",
    "купить",
    "услуг",
    "бесплатн",
    "гарант",
    "акци",
    "пишите",
    "напишите",
    "успей",
    # en
    "subscribe",
    "discount",
    "order now",
    "buy now",
    "special offer",
    "limited",
    "contact us",
    "dm me",
    "sign up",
    "guarantee",
    # xitoy CTA + kripto/spam signaturalari
    "联系",
    "咨询",
    "私聊",
    "购买",
    "优惠",
    "自助",
    "主页",
    "营业",
    "频道",
    "代理",
    "承接",
    "业务",
    "全球",
    "usdt",
    "trx",
    "泰达币",
)


@dataclass(frozen=True)
class Meta:
    """Xabar metama'lumoti — handler aiogram Message'dan ajratib beradi."""

    links: int = 0
    mentions: int = 0
    forwarded: bool = False
    has_keyboard: bool = False
    is_new_member: bool = False


@dataclass
class Verdict:
    score: int
    reasons: list[str] = field(default_factory=list)

    @property
    def summary(self) -> str:
        return f"{self.score}: " + ", ".join(self.reasons) if self.reasons else str(self.score)


# ── Tokenizatsiya ────────────────────────────────────────────────────────────


def tokenize(text: str) -> list[str]:
    """Kichik harf + 3+ belgili so'zlar (raqamlar ham — narx signal beradi)."""
    return [w for w in re.findall(r"\w+", text.lower(), re.UNICODE) if len(w) >= 3]


def _bullet_lines(text: str) -> int:
    """Emoji bilan boshlanadigan qatorlar — reklama "xususiyatlar ro'yxati" shakli."""
    n = 0
    for raw in text.splitlines():
        line = raw.strip()
        if line and _EMOJI_RE.match(line):
            n += 1
    return n


def _caps_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if c.isupper()) / len(letters)


# ── 1-qatlam: evristika ──────────────────────────────────────────────────────


def _count_links(text: str, meta_links: int) -> int:
    """Reklama linklari — dev-hostlar (github, stackoverflow…) hisobga olinmaydi."""
    found = _URL_RE.findall(text)
    low = text.lower()
    dev = sum(1 for h in _DEV_HOSTS if h in low)
    return max(0, max(meta_links, len(found)) - dev)


def heuristic_score(text: str, meta: Meta | None = None) -> Verdict:
    """Reklama SHAKLI + TIJORAT signallari bo'yicha ball (0..100)."""
    meta = meta or Meta()
    score = 0
    reasons: list[str] = []
    n = len(text)
    low = text.lower()
    short = n < FORM_MIN_LEN

    # ── Tijorat signallari (qisqa xabarlarda ham hisoblanadi) ────────────────
    links = _count_links(text, meta.links)
    if links >= 2:
        score += 16
        reasons.append(f"link×{links}")
    elif links >= 1:
        score += 10
        reasons.append("link")

    mentions = max(meta.mentions, len(_MENTION_RE.findall(text)))
    if mentions >= 1:
        score += 6
        reasons.append(f"mention×{mentions}")

    price = bool(_PRICE_RE.search(text))
    if price:
        score += 18
        reasons.append("narx")

    cta = sum(1 for w in _CTA_WORDS if w in low)
    if cta:
        # Cap 5 (3 emas): xizmat reklamasida CTA to'planadi ("kerakmi… taklif qilaman…
        # buyurtma… yozing… narxlar"), toza xabarda esa 1-2 tadan oshmaydi. Bu — linksiz,
        # narxsiz xizmat reklamasini (eng ko'p uchraydigan tur) tutadigan yagona signal.
        score += min(cta, 5) * 8
        reasons.append(f"CTA×{cta}")

    if meta.has_keyboard:
        # Oddiy a'zoning xabarida inline tugma deyarli faqat kanal/bot reklamasida bo'ladi.
        score += 14
        reasons.append("tugma")

    # SOTUV E'LONI: narx + sotuv fe'li birga kelsa — bu deyarli har doim reklama
    # ("kodi sotiladi … Narx: 89$"). Yolg'iz narx zaif signal (narx muhokamasi normal),
    # yolg'iz "sotiladi" ham zaif; BIRGA kelishi esa kuchli.
    sale = any(w in low for w in _SALE_WORDS)
    if price and sale:
        score += 30
        reasons.append("sotuv e'loni")

    # CJK belgilar — kontekstual spam signali (yuqoridagi izohga qarang). Og'ir CJK
    # (≥8) yolg'iz ham o'tadi; 4–7 CJK + har qanday tijorat/CTA signali birga o'tadi.
    cjk = len(_CJK_RE.findall(text))
    if cjk >= 8:
        score += 70
        reasons.append(f"CJK×{cjk}")
    elif cjk >= 4:
        score += 50
        reasons.append(f"CJK×{cjk}")
    elif cjk >= 2:
        score += 22
        reasons.append(f"CJK×{cjk}")

    commercial = bool(price or cta or mentions or meta.has_keyboard or cjk >= 4)

    # ── Shakl signallari (faqat yetarlicha uzun matnda ishonchli) ────────────
    if not short:
        bullets = _bullet_lines(text)
        # Bullet emojilari emoji sanog'idan CHIQARILADI — aks holda bitta shakl
        # ikki marta jarimaga tortilardi (changelog/pet-loyiha noto'g'ri pozitivi).
        emojis = max(0, len(_EMOJI_RE.findall(text)) - bullets)
        if emojis >= 14:
            score += 20
            reasons.append(f"emoji×{emojis}")
        elif emojis >= 8:
            score += 14
            reasons.append(f"emoji×{emojis}")
        elif emojis >= 4:
            score += 8
            reasons.append(f"emoji×{emojis}")

        if bullets >= 5:
            score += 20
            reasons.append(f"emoji-ro'yxat×{bullets}")
        elif bullets >= 3:
            score += 12
            reasons.append(f"emoji-ro'yxat×{bullets}")

        if n >= 500:
            score += 12
            reasons.append("uzun")
        elif n >= 250:
            score += 8
            reasons.append("uzunroq")

        if meta.forwarded:
            score += 12
            reasons.append("forward")
        if _caps_ratio(text) > 0.35:
            score += 6
            reasons.append("CAPS")

    # Yangi a'zo — faqat tijorat/link signali BILAN birga (yangi a'zoning oddiy
    # "salom, savolim bor" xabari jarimasiz qolsin).
    if meta.is_new_member and (commercial or links):
        score += 12
        reasons.append("yangi a'zo")

    # ── Yumshatuvchilar ─────────────────────────────────────────────────────
    if any(w in low for w in _EVENT_WORDS):
        score -= 20
        reasons.append("tadbir e'loni")
    if "?" in text and not price and not cta:
        score -= 10
        reasons.append("savol")

    # ── TIJORAT DARVOZASI ───────────────────────────────────────────────────
    # Tijorat signali umuman bo'lmasa (narx yo'q, CTA yo'q, mention yo'q, tugma yo'q)
    # — bu shunchaki chiroyli formatlangan xabar (changelog, pet-loyiha, kitob
    # ro'yxati). Sof formatlash HECH QACHON jazoga olib kelmasin.
    if not commercial:
        score = min(score, _COMMERCIAL_CAP)

    return Verdict(max(0, min(score, 100)), reasons)


# ── 2-qatlam: o'rganuvchi model (Bayes + o'xshashlik) ────────────────────────


class AdModel:
    """Namunalardan o'rgangan model. `train()` bilan quriladi; yetarli namuna
    bo'lmasa `None` qaytadi va faqat evristika ishlaydi."""

    def __init__(
        self,
        spam_counts: Counter[str],
        ham_counts: Counter[str],
        spam_docs: int,
        ham_docs: int,
        spam_token_sets: list[frozenset[str]],
    ) -> None:
        self._spam = spam_counts
        self._ham = ham_counts
        self._spam_total = sum(spam_counts.values())
        self._ham_total = sum(ham_counts.values())
        self._vocab = len(set(spam_counts) | set(ham_counts))
        self._spam_docs = spam_docs
        self._ham_docs = ham_docs
        self._spam_sets = spam_token_sets

    def prob_spam(self, text: str) -> float:
        """Multinomial Naive Bayes, log-fazoda (underflow bo'lmasin), Laplace=1."""
        toks = tokenize(text)
        if not toks or not self._vocab:
            return 0.5
        docs = self._spam_docs + self._ham_docs
        lp_s = math.log(self._spam_docs / docs)
        lp_h = math.log(self._ham_docs / docs)
        for tok in toks:
            lp_s += math.log((self._spam[tok] + 1) / (self._spam_total + self._vocab))
            lp_h += math.log((self._ham[tok] + 1) / (self._ham_total + self._vocab))
        # log → ehtimollik (barqaror: maksimalni ayiramiz)
        m = max(lp_s, lp_h)
        es, eh = math.exp(lp_s - m), math.exp(lp_h - m)
        return es / (es + eh)

    def max_similarity(self, text: str) -> float:
        """Ma'lum reklamalarga eng yaqin Jaccard o'xshashligi (ko'chirma-spam)."""
        toks = set(tokenize(text))
        if not toks:
            return 0.0
        best = 0.0
        for s in self._spam_sets:
            union = len(toks | s)
            if not union:
                continue
            best = max(best, len(toks & s) / union)
        return best


def train(samples: list[tuple[str, bool]]) -> AdModel | None:
    """samples = [(matn, is_spam)]. Namuna kam bo'lsa None (evristika yolg'iz ishlaydi)."""
    spam_counts: Counter[str] = Counter()
    ham_counts: Counter[str] = Counter()
    spam_sets: list[frozenset[str]] = []
    spam_docs = ham_docs = 0
    for text, is_spam in samples:
        toks = tokenize(text)
        if not toks:
            continue
        if is_spam:
            spam_counts.update(toks)
            spam_sets.append(frozenset(toks))
            spam_docs += 1
        else:
            ham_counts.update(toks)
            ham_docs += 1
    if spam_docs < MIN_SPAM_SAMPLES or ham_docs < MIN_HAM_SAMPLES:
        return None
    return AdModel(spam_counts, ham_counts, spam_docs, ham_docs, spam_sets)


# ── Yakuniy baho ─────────────────────────────────────────────────────────────


def evaluate(text: str, meta: Meta | None = None, model: AdModel | None = None) -> Verdict:
    """Evristika + (bo'lsa) o'rgangan model. 0..100.

    Qisqa xabarlar (< FORM_MIN_LEN) evristika bilan chegaradan O'TOLMAYDI —
    ularni faqat o'rgatilgan model tuta oladi. Bu ataylab: FP qimmat, FN arzon.
    """
    if too_short(text):
        return Verdict(0, ["qisqa"])

    v = heuristic_score(text, meta)
    score, reasons = v.score, list(v.reasons)

    if model is not None:
        sim = model.max_similarity(text)
        if sim >= 0.8:
            score += 40
            reasons.append(f"ko'chirma-spam {sim:.0%}")
        elif sim >= 0.6:
            score += 25
            reasons.append(f"o'xshash {sim:.0%}")

        p = model.prob_spam(text)
        if p >= 0.90:
            score += 25
            reasons.append(f"bayes {p:.0%}")
        elif p <= 0.10:
            # Model ishonch bilan "toza" deydi → evristikani yumshatamiz
            score -= 20
            reasons.append(f"bayes-toza {p:.0%}")

    return Verdict(max(0, min(score, 100)), reasons)
