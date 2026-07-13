# VectorGuard — 20/100 → 100/100 Yo'l Xaritasi

> **Maqsad:** Ishlaydigan captcha-botdan (hozir) → yetakchi Telegram himoya & moderatsiya
> platformasiga (Rose, Combot, Shieldy, GroupHelp darajasi).
>
> Boshlang'ich: 2026-07-01 · So'nggi yangilanish: 2026-07-01
> Kod: ~4500 satr (src) + ~1400 satr test (**94 test**) · Baho: **20 → ~57/100**
>
> **✅ FAZA 0** (Poydevor) · **🟠 FAZA 1** (anti-flood + welcome/rules, yengil) · **🟡 FAZA 2**
> (to'liq moderatsiya + analytics + Mini App dashboard, A→D to'lqinlar) — **hammasi BAJARILDI**.
> Har ish **audit → implement → adversarial verify → jonli deploy** sikli bilan.

---

## 1. Executive Summary

VectorGuard hozir **mustahkam yadroga** ega: slider-captcha, guard-bot flow (Bot API 10.1),
post-entry restrict/kick, multi-bot, i18n, admin panel. Bu **MVP** — bir vazifani
(kirish tekshiruvi) yaxshi bajaradi.

Lekin **100 ballik mahsulot** — bu to'liq **guruh operatsion markazi**: bir nechta captcha
turi, anti-spam ML, moderatsiya vositalari, analytics, federation, to'liq Mini App
dashboard va monetizatsiya. Hozir bularning **~80%'i yo'q**.

Quyida 10 kategoriya × 10 ball = 100 ball tizimi bo'yicha **aniq yetishmovchiliklar** va
**bosqichli reja** keltirilgan.

> **📌 Progress (2026-07-01):**
> - **FAZA 0 (Infratuzilma) 100%** — 57 test, Alembic, DB-agnostik, Redis-ready, logging,
>   Prometheus, crash recovery, retry+circuit breaker. Infra **1 → 8**.
> - **FAZA 1 (yengil ko'lam)** — anti-flood + welcome media + /rules (71 test). Foydalanuvchi
>   qaroriga ko'ra captcha variety / CAS / profil / risk kechiktirildi. Anti-spam **3→5**, A'zo **3→5**.
> - **FAZA 2 (BAJARILDI, keng ko'lam)** — to'liq moderatsiya (ban/mute/kick/warn/tban/tmute + filtrlar
>   + note/#trigger + purge + mod log) + analytics (/stats+ · Grafana · weekly digest) + **Mini App
>   dashboard** (initData-auth API + static SPA). 4 to'lqin (A→D) ketma-ket, har biri verify+deploy.
>   Federation/Reyd kechiktirildi. Moderatsiya **0→8**, Analytics **2→7**, Dashboard **1→5**.
> - Umumiy **~25 → ~57**. Keyingi eng katta bo'shliq: **monetizatsiya (0)** — Faza 3.

---

## 2. Ball Matritsasi — Hozir va Maqsad

| # | Kategoriya | Boshi | Hozir | Maqsad | Bo'shliq |
|---|-----------|:-----:|:-----:|:------:|:-------:|
| 1 | Captcha & Verifikatsiya | 6 | 6 | 10 | 4 |
| 2 | Moderatsiya vositalari | 0 | **8** ⬆ | 10 | 2 |
| 3 | Anti-spam & ML himoya | 3 | **7** ⬆ | 10 | 3 |
| 4 | Yangi a'zo boshqaruvi | 3 | 5 | 10 | 5 |
| 5 | Analytics & Hisobot | 2 | **7** ⬆ | 10 | 3 |
| 6 | Admin panel & UX | 4 | **6** ⬆ | 10 | 4 |
| 7 | Mini App Dashboard | 1 | **5** ⬆ | 10 | 5 |
| 8 | Infratuzilma & Sifat | 1 | 8 | 10 | 2 |
| 9 | Lokalizatsiya | 5 | 5 | 10 | 5 |
| 10 | Monetizatsiya & Scale | 0 | 0 | 10 | **10** |
| | **JAMI** | **25** | **57** ⬆ | **100** | **43** |

> **O'zgargan:** Faza 0 (Infra 1→8), Faza 1 (Anti-spam+A'zo), Faza 2 (**Moderatsiya 0→8**,
> Anti-spam 5→7, **Analytics 2→7**, Panel 4→6, **Dashboard 1→5**). Eng katta bo'shliq endi:
> **monetizatsiya (0)** — Faza 3. Federation/Reyd kechiktirilgan.

---

## 3. Bosqichli Reja (4 faza)

### ✅ FAZA 0 — Poydevor mustahkamligi (20 → 33 ball) — **BAJARILDI (2026-07-01)**
*Ishonchlilik va sifat — mavjud funksiyani "prod-ready" qilish*

| Feature | Ball | Effort | Holat / Bajarilgan |
|---------|:----:|:------:|--------------------|
| **Pytest to'plami** (unit + integration) | +3 | O'rta | ✅ **57 test** — security/db/sweep/verify/cache/metrics/db_agnostic/resilience |
| **DB-agnostik moslashuv** (SQLite/PostgreSQL/MySQL) | +2 | O'rta | ✅ `db/engine.py` dialekt-aware kwargs; `DATABASE_URL` almashtirish kifoya |
| **Redis-ready abstraksiya** (rate-limit/cache) | +2 | O'rta | ✅ `core/cache.py` Protocol — default in-memory, `REDIS_URL`→Redis |
| **Alembic migratsiyalar** (schema versioning) | +2 | Kichik | ✅ startup `upgrade_to_head` (3× retry, keyin fatal); `create_all` olib tashlandi |
| **Structured logging** (JSON, Sentry EMAS) | +1 | Kichik | ✅ `core/logging.py` structlog — `LOG_JSON` (console/JSON), to'liq traceback |
| **Health/metrics endpoint** (Prometheus) | +1 | Kichik | ✅ `/health` (DB ping+bot soni) + `/metrics` — 7 metrika (join/verify/slide/kick/groups/retry/circuit) |
| **Graceful crash recovery** (02:59 tekshiruv) | +1 | Kichik | ✅ Diagnostika: crash EMAS (25 toza start=stop). Startup degradation + sweep backoff + SQLite WAL/busy_timeout + webhook 200 + systemd `Restart=always`+StartLimit |
| **Retry + circuit breaker** (Telegram API) | +1 | Kichik | ✅ aiogram middleware — transient retry+backoff, RetryAfter cap, per-bot in-memory circuit (5 xato→30s), +kick ban/unban fix |

> **Metodika:** Har qadam **audit workflow** (5 o'lchamli failure surface tahlili) →
> implement → **adversarial verify workflow** (skeptiklar, real bug topib tuzatilgan) →
> jonli deploy. Grace recovery: 1 bug (upsert_group race) topib SAVEPOINT bilan tuzatildi.
> Retry/CB: 4 skeptik, 0 bug (aiogram manbasi bilan tasdiqlangan).
>
> **Qarorlar (foydalanuvchi):** SQLite hozircha yetarli, LEKIN kod DB-agnostik +
> Redis-ready (kelajakda kodsiz Postgres/MySQL/Redis). Sentry **ishlatilmaydi** —
> structured logging yetarli. Circuit breaker **in-memory** (process-local, Redis kerak emas).

**Natija: ~33/100** — Poydevor prod-ready. ✅

---

### 🟠 FAZA 1 — Anti-spam & A'zo tajribasi (33 → ~36 ball) — **QISMAN (yengil ko'lam)**
*Foydalanuvchi qarori (8 savolli sessiya, 2026-07-01): og'ir anti-spam mashinasi EMAS —
faqat anti-flood + welcome/rules. Captcha slider yetarli, tashqi bog'liqlik/qattiq cheklov yo'q.*

| Feature | Kategoriya | Ball | Holat |
|---------|-----------|:----:|-------|
| **Anti-flood** (X xabar/Y soniya → vaqtinchalik mute) | Anti-spam | +2 | ✅ **BAJARILDI** — `bot/antiflood.py` message OUTER middleware, per-bot admin kesh, Redis fail-open |
| **Welcome media** (rasm/video/GIF + caption) | A'zo | +2 | ✅ **BAJARILDI** — `send_welcome`, panel FSM media capture, HTML-escape |
| **Rules buyrug'i** (/rules, /setrules + panel) | A'zo | +1 | ✅ **BAJARILDI** — RulesFSM, guruh menyusi, i18n |
| Matematik captcha ("7+3=?") | Captcha | +1 | ⏸️ Rad etildi — bot yechadi, xavfsizlik bermaydi |
| Emoji/rasm captcha | Captcha | +1 | ⏸️ Kechiktirildi — slider yetarli |
| Tugma captcha ("robot emasman") | Captcha | +1 | ⏸️ Kechiktirildi (fallback qiymat, past ROI) |
| Admin captcha tanlovi | Captcha | +1 | ⏸️ Kechiktirildi |
| **CAS integratsiya** (Combot global ban) | Anti-spam | +2 | ⏸️ Rad etildi — tashqi bog'liqlik istalmadi |
| Stop-word / link filtri | Anti-spam | +1 | ⏸️ Kechiktirildi (moderatsiya — Faza 2) |
| Yangi a'zo cheklovi (24s taqiq) | Anti-spam | +1 | ⏸️ Rad etildi — captcha o'tganга ishonch |
| Profil tekshiruvi (scam username/no photo) | Anti-spam | +2 | ⏸️ Rad etildi — yengil yondashuv |
| Bot xatti-harakat skori (risk ball) | Anti-spam | +2 | ⏸️ Rad etildi — murakkablik istalmadi |

**Natija: ~36/100** — Anti-flood himoyasi + media welcome + qoidalar. Har ish audit→verify→deploy
sikli bilan (verify 3 bug topib tuzatdi: HTML-escape ×2, Redis fail-open).

> **Ochiq trade-off (ongli):** CAS/profil/risk/yangi-a'zo-cheklovi yo'q → sliderni yechib
> flood-siz spam qilgan aktyor to'xtatilmaydi. Spam real muammo bo'lsa, rad etilgan qatlamlar
> tayyor turadi (bu jadval). ⏸️ = qaror bilan kechiktirildi, ⬜ (Faza 2/3) = hali ko'rilmagan.

---

### ✅ FAZA 2 — Moderatsiya & Analytics (~36 → ~57 ball) — **BAJARILDI (2026-07-01)**
*Foydalanuvchi qarori (8 savolli sessiya): TO'LIQ moderatsiya + to'liq analytics. 4 to'lqin
(A→D) ketma-ket qurildi, har biri audit→verify→deploy bilan. 94 test o'tadi.*

| Feature | To'lqin | Ball | Holat |
|---------|:------:|:----:|-------|
| **Mute/Ban/Kick/Unban** (/ban /mute /kick /unban + reply) | A | +2 | ✅ Kerak |
| **Vaqtinchalik jazolar** (/tmute /tban — muddat bilan) | A | +1 | ✅ Kerak |
| **Warn tizimi** (/warn /unwarn — N → auto-jazo) | A | +2 | ✅ Kerak |
| **Mod log** (DB'da + /modlog ko'rish) | A | +1 | ✅ Kerak (kanal EMAS) |
| **Xabar tozalash** (/del /purge + service auto-delete) | A | +1 | ✅ Kerak |
| **So'z filtri (blacklist)** (taqiqlangan so'z → o'chirish+warn) | B | +1 | ✅ Kerak |
| **Link/reklama filtri** | B | +1 | ✅ Kerak |
| **Note/#trigger tizimi** (#salom → avtomatik javob) | B | +2 | ✅ Kerak |
| **/stats+ kengaytirilgan** (bot ichida dinamika/konversiya) | C | +1 | ✅ Kerak |
| **A'zolar dinamikasi** (o'sish, churn, faol soatlar) | C | +2 | ✅ Kerak |
| **Captcha konversiya** (% o'tish, o'rtacha vaqt) | C | +1 | ✅ Kerak |
| **Bloklangan bot qiymati** (ROI ko'rsatkichi) | C | +1 | ✅ Kerak |
| **Haftalik digest** (avtomatik hisobot) | C | +1 | ✅ Kerak |
| **Grafana dashboard** (mavjud Prometheus'dan) | C | +2 | ✅ Kerak (arzon) |
| **Mini App dashboard** (static SPA + initData API) | D | +3 | ✅ BAJARILDI — Next.js o'rniga static SPA (API frontend-agnostik) |
| Alohida log kanali | — | — | ⏸️ Rad — DB yetarli |
| Federation (umumiy ban) | — | +2 | ⏸️ Kechiktirildi |
| Reyd himoyasi (lockdown) | — | +2 | ⏸️ Kechiktirildi |

**Natija: ~57/100** — to'liq moderatsiya platformasi + boy analytics + Mini App dashboard.

> **To'lqinlar (hammasi ✅):** A `bot/handlers/moderation.py` (ban/mute/kick/warn/tban/tmute/del/
> purge/modlog + service tozalash) · B `filters.py` (blacklist word-boundary + link filtri + note/
> #trigger + FilterCache) · C `services/analytics.py` (/stats+ · Grafana `docs/grafana/` · weekly
> digest) · D `api/dashboard.py` + `webapp/dashboard.html` (initData-auth Mini App).
> **Mini App:** yagona Telegram Mini App uchun Next.js build-pipeline ortiqcha — static SPA tanlandi;
> `api/dashboard.py` frontend-agnostik, xohlansa keyin Next.js frontend qo'shsa bo'ladi.

---

### 🟢 FAZA 3 — Dashboard, Scale & Monetizatsiya (76 → 100 ball)
*Platforma → biznes*

| Feature | Kategoriya | Ball | Effort | Holat |
|---------|-----------|:----:|:------:|:-----:|
| **To'liq Mini App Dashboard** (Next.js: guruhlar, sozlama, analytics) | Dashboard | +5 | Katta | ⬜ |
| **Real-time analytics grafik** (Chart.js — jonli join/spam) | Dashboard | +2 | O'rta | ⬜ |
| **Vizual sozlama editori** (captcha/welcome/filter — kodsiz) | Dashboard | +2 | O'rta | ⬜ |
| **AI spam detektor** (Claude/ML — kontekstли spam aniqlash) | Anti-spam | +2 | Katta | ⬜ |
| **AI welcome/moderator** (shaxsiylashtirilgan xabar, savol-javob) | A'zo | +1 | O'rta | ⬜ |
| **Premium tier** (subscription: ko'proq guruh, AI, analytics) | Monetizatsiya | +3 | O'rta | ⬜ |
| **Telegram Stars to'lov** (bot ichida premium sotib olish) | Monetizatsiya | +2 | O'rta | ⬜ |
| **White-label** (o'z brendi bilan bot — B2B) | Monetizatsiya | +2 | Katta | ⬜ |
| **Referral tizimi** (do'st taklif → bonus) | Monetizatsiya | +1 | Kichik | ⬜ |
| **Multi-tenant scale** (1000+ guruh, sharding, queue) | Infra | +2 | Katta | ⬜ |
| **Backup & disaster recovery** (avtomatik DB backup, failover) | Infra | +1 | O'rta | ⬜ |

**Natija: 100/100** — Yetakchi SaaS platforma.

---

## 4. Kategoriyalar bo'yicha chuqur tahlil

### 1️⃣ Captcha & Verifikatsiya (6/10)
**Bor:** Slider WebApp, anti-cheat (slide_ms), guard-bot flow, post-entry restrict.
**Yetishmaydi:** Captcha xilma-xilligi (math, emoji, rasm, tugma), admin tanlovi,
qiyinlik darajasi, adaptiv captcha (shubhali → qiyinroq).

### 2️⃣ Moderatsiya vositalari (0/10) 🔴 ENG KATTA BO'SHLIQ
**Bor:** Hech nima (faqat kirish nazorati).
**Yetishmaydi:** warn/mute/ban/kick buyruqlari, filter/note, so'z filtri, xabar tozalash,
log kanali, federation. Bu **Rose/GroupHelp'ning yadrosi**.

### 3️⃣ Anti-spam & ML (3/10)
**Bor:** nonce, rate-limit, slide_ms anti-cheat.
**Yetishmaydi:** CAS ban, anti-flood, profil tekshiruvi, risk-skoring, AI spam detektor,
reyd himoyasi. Professional botlar buni **avtomatik** qiladi.

### 4️⃣ Yangi a'zo boshqaruvi (3/10)
**Bor:** Matnli welcome, timeout.
**Yetishmaydi:** Media welcome, qoidalar, tugmalar, yangi a'zo cheklovi (birinchi 24s),
xush kelibsiz seriyasi.

### 5️⃣ Analytics & Hisobot (2/10)
**Bor:** Oddiy /stats (jami/approved/declined/timeout).
**Yetishmaydi:** Grafiklar, dinamika, konversiya, digest, bloklangan bot qiymati,
eksport (CSV/PDF).

### 6️⃣ Admin panel & UX (4/10)
**Bor:** Inline panel (stats/welcome/timeout/lang), custom emoji, deep-link.
**Yetishmaydi:** Barcha sozlamalar bir joyda, vizual editor, ko'p admin rollari,
tez sozlash sehrgari.

### 7️⃣ Mini App Dashboard (1/10)
**Bor:** Faqat captcha WebApp (slider).
**Yetishmaydi:** To'liq boshqaruv dashboard — guruhlar, analytics, sozlama, real-time.

### 8️⃣ Infratuzilma & Sifat (1 → **8/10**) ✅ FAZA 0
**Bor:** systemd (`Restart=always`+StartLimit), Cloudflare tunnel, **57 test**, **Alembic**
migratsiyalar, **structured logging** (JSON), **Prometheus** /health+/metrics, **DB-agnostik**
(SQLite/PG/MySQL-ready), **Redis-ready** cache, **SQLite WAL**+busy_timeout, **retry+circuit
breaker** (Telegram API), graceful startup degradation.
**Yetishmaydi (2 ball, Faza 3):** CI/CD pipeline, avtomatik backup & disaster recovery,
multi-tenant scale (sharding/queue). Sentry — **ataylab yo'q** (structured logging yetarli).

### 9️⃣ Lokalizatsiya (5/10)
**Bor:** uz/ru/en (bot + WebApp), til tanlash.
**Yetishmaydi:** Ko'proq til, RTL, guruh-darajali til, pluralization, tarjima sifati.

### 🔟 Monetizatsiya & Scale (0/10) 🔴
**Bor:** Hech nima.
**Yetishmaydi:** Premium, Stars to'lov, white-label, multi-tenant scale, referral.
Bu **biznes modeli**.

---

## 5. Tavsiya etilgan tartib (ROI bo'yicha)

1. ~~**FAZA 0 (Infra)** — poydevor.~~ ✅ **BAJARILDI** (testlar+Alembic+DB-agnostik+Redis-ready+
   logging+metrics+crash-recovery+retry/CB). Sentry — ataylab tashlab ketildi.
2. **FAZA 1 (Anti-spam)** — bu **asosiy qiymat** (bot to'xtatish). CAS + anti-flood tez ROI. ← **KEYINGI**
3. **FAZA 2 (Moderatsiya)** — Rose'ga raqobat. Warn/mute/ban + analytics.
4. **FAZA 3 (Dashboard + Pul)** — differensiatsiya va daromad.

### Tez g'alabalar (kichik effort, katta ta'sir):
- ✅ **Pytest asosiy oqim (+3 ball) — BAJARILDI** (57 test)
- ⬜ Matematik + tugma captcha (+2 ball, 1 kun)
- ⬜ Mute/Ban/Kick buyruqlari (+2 ball, 1 kun)
- ⬜ Welcome media + rules (+3 ball, 1 kun)
- ⬜ CAS integratsiya (+2 ball, yarim kun)

**Keyingi 4 ta = +9 ball (~33 → 42) ~1 haftada.**

---

## 6. Xulosa

VectorGuard **20 balldan 100 ballga** yetish uchun 3 narsa kerak:

1. **Kenglik** — captcha bitta emas, moderatsiya to'liq, anti-spam aqlli.
2. **Chuqurlik** — analytics, dashboard, AI — professional daraja.
3. **Ishonchlilik** — testlar, monitoring, scale — prod-ready.

Yadro (kirish tekshiruvi) **mustahkam** — endi uning atrofiga **platforma** qurish kerak.
Eng katta ta'sir: **moderatsiya (0→10)** va **anti-spam ML (3→10)** — bu VectorGuard'ni
oddiy captcha-botdan **guruh himoya markaziga** aylantiradi.

---

## 7. Bajarilgan ishlar jurnali (changelog)

| Sana | Faza | Ish | Natija |
|------|:----:|-----|--------|
| 2026-07-01 | 0 | Pytest to'plami poydevori | 30 test (security/db/sweep/verify) |
| 2026-07-01 | 0 | DB-agnostik moslashuv | `db/engine.py` dialekt-aware; 34 test |
| 2026-07-01 | 0 | Redis-ready abstraksiya | `core/cache.py` Protocol; 41 test |
| 2026-07-01 | 0 | Alembic migratsiyalar | startup `upgrade_to_head`; `create_all` olib tashlandi |
| 2026-07-01 | 0 | Structured logging | `core/logging.py` structlog (JSON/console) |
| 2026-07-01 | 0 | Health/metrics endpoint | `/health`+`/metrics` Prometheus; 44 test |
| 2026-07-01 | 0 | Graceful crash recovery | crash EMAS tashxis; startup degrade+WAL+sweep backoff+systemd; 46 test (1 bug tuzatildi) |
| 2026-07-01 | 0 | Retry + circuit breaker | aiogram middleware+per-bot circuit; 57 test (0 bug, +kick fix) |
| 2026-07-01 | 1 | Qaror sessiyasi (8 savol) | Yengil ko'lam tanlandi: anti-flood + welcome/rules; qolgani kechiktirildi |
| 2026-07-01 | 1 | Anti-flood | message OUTER middleware, admin kesh, Redis fail-open |
| 2026-07-01 | 1 | Welcome media + /rules | send_welcome (media), panel FSM, /rules /setrules; 71 test (3 bug tuzatildi) |
| 2026-07-01 | 2 | Qaror sessiyasi (8 savol) | Keng ko'lam: to'liq mod + analytics; Federation/Reyd kechiktirildi; A→D to'lqinlar |
| 2026-07-01 | 2A | Mod core | ban/mute/kick/warn/tban/tmute/del/purge/modlog + service tozalash; verify 1 bug (purge cap) |
| 2026-07-01 | 2B | Content filtrlar | blacklist(word-boundary)+link+note/#trigger+FilterCache; verify 1 bug (#trigger IndexError) |
| 2026-07-01 | 2C | Analytics | extended /stats + Grafana dashboard/docs + weekly digest; verify 0 bug |
| 2026-07-01 | 2D | Mini App dashboard | initData-auth API + static SPA + WebApp tugma; verify 0 bug (security) |

> **Metodika:** har qadam **audit → implement → adversarial verify (workflow) → jonli deploy**.
> Baho: **20 → ~57/100**. Keyingi: **Faza 3** (monetizatsiya, AI, scale) yoki prod tayyorgarligi.
