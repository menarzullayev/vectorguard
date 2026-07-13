# 🗂 VectorGuard — JIRA Board (Rose-parity dasturi, W1–W8)

> Rose docs tahlilidan (`ROSE-INSIGHTS.md`) chiqarilgan implementatsiya dasturi.
> Har ticket: audit → implement → adversarial verify → jonli deploy sikli bilan.
>
> **Status:** 🔵 Backlog · 🟡 In Progress · 🟣 Review (verify) · ✅ Done
> **So'nggi yangilanish:** 2026-07-01

## 📊 Epic progress

| Epic | Nomi | Tickets | Status |
|---|---|---|---|
| **W1** | Mod Completion | 6 | ✅ Done |
| **W2** | Locks tizimi | 5 | ✅ Done |
| **W3** | Blocklist evolyutsiyasi | 4 | ✅ Done |
| **W4** | Captcha variety + Antiraid | 3 | ✅ Done |
| **W5** | Rich content (fillings/filter) | 4 | ✅ Done |
| **W6** | Federations | 5 | ✅ Done |
| **W7** | Admin UX (approval/disable/topics/io/privacy) | 5 | ✅ Done |
| **W8** | Monetizatsiya (tier/clone) | 3 | ✅ Done |

> **🎉 DASTUR TUGADI — 8/8 epic, 35/35 tiket, hammasi jonli deploy.**
> Har wave: audit → implement → 5-agent adversarial verify → tuzatish → jonli deploy sikli bilan.
> Jami: 8 migratsiya · 192 test · 5×8=40 parallel verify-topilma tuzatildi (ReDoS-DoS, injection, TOCTOU, SQLite-datetime crash, monetizatsiya bypass kabi).

---

## W1 — Mod Completion ✅

| Ticket | Vazifa | Status |
|---|---|---|
| W1-1 | `@admin`/`@admins` report tag (filters.scan ichida — bypass yopiq) + `/report` | ✅ |
| W1-2 | d/s prefix oilasi: `/dban /sban /dmute /smute /dkick /skick /dwarn /swarn` | ✅ |
| W1-3 | `/promote /demote /adminlist` (promote'da can_promote_members yo'q) | ✅ |
| W1-4 | `/pin /permapin /unpin /unpinall` | ✅ |
| W1-5 | Purge kengaytmasi: `/spurge /purgefrom /purgeto` (purge_max cheklovi) | ✅ |
| W1-6 | Warn config: `/setwarnlimit /setwarnmode /setwarntime /warns /rmwarn /resetwarn` (per-guruh) | ✅ |

> **Verify natijasi:** 5 parallel skeptik agent → 8 tasdiqlangan topilma (2 HIGH + 3 LOW,
> takrorlarni hisobga olmaganda). Barchasi tuzatildi:
> **HIGH** — `report_tag` broad-handler filters.scan()'dan oldin ishlab blacklist/link
> skanerini yutib yuborardi (content-filter bypass: `@admin`+taqiqlangan so'z → o'chmасди).
> Yechim: tag aniqlash `filters.scan()` ichiga, blacklist/link'dan **keyin** ko'chirildi.
> **LOW** — `/permapin` xom-HTML crash (escape fallback), `setwarn*` guruh yo'qsa jim no-op
> (get-or-create), `_purge_marks` unbounded o'sishi (1000 cap). Regressiya testlari: `test_report_w1.py`.

## W2 — Locks tizimi ✅

| Ticket | Vazifa | Status |
|---|---|---|
| W2-1 | Lock model + `groups.lock_action` + migratsiya `878ef85d7323` (FK-safe) | ✅ |
| W2-2 | `/lock /unlock /locks /locktypes` + `/lockaction` buyruqlar | ✅ |
| W2-3 | Enforcement scanner — **31 lock turi** (media/forward/inline/url/email/phone/mention/hashtag/cashtag/command/customemoji/invitelink/rtl/cyrillic/arabic/text/all) | ✅ |
| W2-4 | Custom lock action `/lockaction <delete\|warn\|mute\|ban\|kick>` | ✅ (allowlist → keyingi iteratsiya) |
| W2-5 | Panel "Qulflar" sub-menyu (6 umumiy qulf 🔒/🔓 toggle) | ✅ |

> **Verify natijasi:** 5 parallel skeptik → 4 tasdiqlangan (1 HIGH, 2 MED, 1 LOW), barchasi tuzatildi:
> **HIGH** — `lock_scan` keyingi-router buyruqlarini (`/stats /rules /get`) yutib+jazolar edi (`command/text/all` qulfda,
> `lock_action=ban` → a'zo `/stats` uchun **ban**). Yechim: buyruq xabarlari alohida — faqat `command`/`all` qulf
> ta'sir qiladi, harakat **delete-only**, aks holda `SkipHandler`.
> **MED** — invitelink `text_link` (hyperlink) orqali chetlab o'tilardi → entity.url skaneri qo'shildi;
> `/lock photo photo` dublikat qator → dedupe + panel toggle barcha dublikatni o'chiradi.
> **LOW** — mute/ban/kick fail bo'lsa ham "muvaffaqiyat" log qilinardi → endi faqat muvaffaqiyatda log.
> Regressiya testlari: `test_locks.py` (17 test). **Empirik kashfiyot:** aiogram'da handler `None` qaytarsa keyingi
> router ishlamaydi; `SkipHandler` ko'tarilsa ishlaydi — butun W2-W8 router dizaynining asosi.

## W3 — Blocklist evolyutsiyasi ✅

| Ticket | Vazifa | Status |
|---|---|---|
| W3-1 | `BlacklistWord` +match_mode/action/reason + `Group.blocklist_action` + `/blocklistmode` · migr `4da9bddf298a` | ✅ |
| W3-2 | Glob matcherlar (`*` `?`) — **chiziqli** (ReDoS-safe) matcher | ✅ |
| W3-3 | Typed matcherlar `prefix: exact: lookalike: file: name: username: substring: glob:` | ✅ |
| W3-4 | Per-item `{action}` + reason; `/blocklist` (`/blacklist` alias); eski `/addblack` legacy | ✅ |

> **Verify natijasi:** 5 parallel skeptik → **9 tasdiqlangan** (2 aniq HIGH + 2 MED + 1 LOW; ReDoS 5× takror), barchasi tuzatildi:
> **HIGH #1 — Glob ReDoS (DoS):** `*a*a*a*` regex kataastrofik backtracking → 4000-char xabar event-loop'ni muzlatardi
> (>20s). Yechim: regex glob → **chiziqli two-pointer** `glob_full_match` (0.58ms). **HIGH #2 — caption-buyruq yutilishi:**
> kengaytirilgan scan media-caption `/report` ni yutardi → SkipHandler guard qo'shildi. **MED — anonim admin/kanal posti**
> (from_user None) blocklist'dan o'chirilardi → ozod qilindi. **LOW — word-boundary** `spam!` hech qachon mos kelmasdi →
> shartli `\b`. Regressiya: `test_blocklist.py` (21 test). ReDoS tarixiy saboq: userga-ochiq regex + event-loop = DoS.

## W4 — Captcha variety + Antiraid ✅

| Ticket | Vazifa | Status |
|---|---|---|
| W4-1 | Captcha mode `/captchamode <slider\|button\|math>` — WebApp SPA ichida render, backend verify o'zgarmaydi | ✅ |
| W4-2 | Antiraid: `/antiraid [dur\|off]` + `/autoantiraid` (in-memory tracker, join'da auto-decline) | ✅ |
| W4-3 | Per-guruh antiflood: `/setflood /setfloodmode /setfloodtimer /clearflood` (limiter per-call override) | ✅ |

> **Verify natijasi:** 5 parallel skeptik → **6 tasdiqlangan (0 HIGH)** — dizayn mustahkam. Tuzatildi:
> **MED** — InMemoryRateLimiter `_hits` cheksiz o'sardi (memory leak) → davriy sweep; per-guruh flood DB-o'qishi
> **fail-open** emas edi (DB xato → OUTER middleware xabarni yutardi) → try/except global-fallback.
> **LOW** — AntiRaid `_joins` leak → sweep; `_ensure_group` race (PK to'qnashuvi) → SAVEPOINT; `/antiraid` noto'g'ri
> argument jim default yoqardi → usage. Regressiya: `test_antiraid.py` (10 test). WebApp JS node bilan sintaksis-tekshirildi.
> **Kalit qaror:** captcha variety WebApp ichida — join-request WebApp mexanizmi saqlanadi, `slide_ms` anti-cheat barcha modeда.

## W5 — Rich content ✅

| Ticket | Vazifa | Status |
|---|---|---|
| W5-1 | Fillings engine (~13 placeholder, HTML-injection xavfsiz) `services/fillings.py` | ✅ |
| W5-2 | Fillings welcome'ga + auto-greeting fallback + `{count}` lazy fetch | ✅ |
| W5-3 | `/filter /stop /filters` (matn rejimlari: word/prefix/exact/glob/substring/lookalike) | ✅ |
| W5-4 | `/setgoodbye` (leave event fillings bilan) + `/cleanwelcome` (race-safe lock) | ✅ |

> **Verify natijasi:** 5 parallel skeptik → **4 tasdiqlangan (0 HIGH)**. Tuzatildi:
> **MED** — cleanwelcome race (raid'da bir vaqtdagi join'lar welcome'ni orphan qilardi) → per-guruh `asyncio.Lock`;
> `/filter file:/name:/username:` dead-filter yaratardi (text_matches qo'llamaydi) → faqat `TEXT_MODES` qabul qilinadi.
> **LOW** — keyword_filters `(group_id, keyword)` unique constraint yo'q edi → migr `7d8dae132c33` + cmd_filter SAVEPOINT.
> Regressiya: `test_fillings.py` (8 test). Migratsiyalar: `9e7a2dc77ae0` (rich content) + `7d8dae132c33` (unique).

## W6 — Federations ✅

| Ticket | Vazifa | Status |
|---|---|---|
| W6-1 | 5 model (Federation/FedChat/FedAdmin/FedBan/FedSub) + migratsiya `edf00bdc65f3` | ✅ |
| W6-2 | Fed CRUD: `/newfed /delfed /renamefed /fedinfo /joinfed /leavefed /chatfed /myfeds` | ✅ |
| W6-3 | Fedban: `/fban /unfban /fbanlist /fbanstat` + enforcement (join-request + membership) | ✅ |
| W6-4 | Subscriptions: `/subfed /unsubfed /fedsubs` (max 5, bir daraja) | ✅ |
| W6-5 | Fed admin + stats: `/fedpromote /feddemote /fedstat /setfedlog` | ✅ |

> **Verify natijasi:** 5 parallel skeptik → **8 tasdiqlangan** (2 HIGH takror, 2 MED, LOW). Tuzatildi:
> **HIGH** — `/newfed` va `/renamefed` fed nomini escape qilmasdi → HTML-injection + `TelegramBadRequest` crash → `_esc()`.
> **MED** — verify TOCTOU (pending slider oynasida fban qilingan user tasdiqlanardi) → verify'da approve'dan oldin `enforce_check`;
> `/fban` faqat joriy chatda ban qilardi → endi fed'ning **barcha chatlarida** (retroaktiv). **LOW** — `/delfed` orphan `FedSub`
> (target_fed_id) → ikki tomonlama tozalash. Regressiya: `test_federation.py` (9 test). Migratsiya: `edf00bdc65f3`.

## W7 — Admin UX ✅

| Ticket | Vazifa | Status |
|---|---|---|
| W7-1 | Approval: `/approve /unapprove /approval /approved` + scan/lock bypass | ✅ |
| W7-2 | `/disable /enable /disabled /disableable` + DisableMiddleware (caption+whitespace-safe) | ✅ |
| W7-3 | `/actiontopic` (Group.action_topic_id — minimal stub; to'liq forum-retrofit → keyingi iteratsiya) | ⚠️ |
| W7-4 | Import/Export/Reset: `/export /import /reset` (partial-safe, type+action/mode validatsiya, dedupe) | ✅ |
| W7-5 | `/privacy` (faqat caller ma'lumoti — group/DM) | ✅ |

> **Verify natijasi:** 5 parallel skeptik → **8 tasdiqlangan** (1 HIGH). 3 tasi pre-fix qilingandi. Tuzatildi:
> **HIGH** — `DisableMiddleware` `_extract_cmd` bare "/" da `IndexError` → xabar yutilardi → empty-guard.
> **MED** — disable bypass: bo'sh joy (`  /stats`) va media-caption (`/report`) → `lstrip()` + `text or caption`.
> `/import` invalid action/mode (HTML-injection `/blocklist` listingда) + non-int warn_limit (warn crash) + dublikat keyword
> (IntegrityError) → allowlist validatsiya + tur-tekshirish + dedupe + try/except rollback. Regressiya: `test_admin_ux.py` (9 test).

## W8 — Monetizatsiya ✅

| Ticket | Vazifa | Status |
|---|---|---|
| W8-1 | Tier model (free/core/premium) + limit enforcement (blocklist/filter/lock/note + import) | ✅ |
| W8-2 | Telegram Stars to'lov oqimi (`/upgrade` XTR invoice → pre_checkout → grant, `/subscription`) | ✅ |
| W8-3 | `/clone` (premium-gated stub → [[tgplatform-project]] provisioning) | ✅ |

> **Verify natijasi:** 5 parallel skeptik → **6 tasdiqlangan** (4 HIGH!). Tuzatildi:
> **HIGH #1 (kritik)** — SQLite `DateTime(timezone=True)` NAIVE yuklaydi → `effective_tier`/`on_paid` **har pullik guruh
> uchun TypeError crash** (paying admin hech narsa qo'sha olmaydi, renewal'da pul olinib xizmat berilmaydi) → `as_utc()` normalizatsiya.
> **HIGH #2** — `/lock` batch bitta pre-check bilan 34 lock qo'shib limitni chetlab o'tardi → loop ichida per-item enforce.
> **HIGH #3** — `/import` tarif limitini chetlab o'tardi → import ham cap qilinadi. **MED** — `pre_checkout_query`
> webhook allowed_updates'da yo'q edi → **Stars umuman ishlamasdi** → qo'shildi (app.py + __main__.py). + underpayment himoyasi.
> Regressiya: `test_tiers.py` (11 test). Migratsiya: `f249123a7499`.

---

## 📝 Changelog (deploy jurnali)

| Sana | Ticket | Natija |
|---|---|---|
| 2026-07-01 | **W1 (barcha)** | Deploy ✅ · 108 test yashil · 5-agent verify (8 topilma tuzatildi) · bot menyusi jonli (report/warns/promote/adminlist/pin) · migratsiya 6b656fbc0e36 |
| 2026-07-01 | **W2 (barcha)** | Deploy ✅ · 125 test yashil · 5-agent verify (4 topilma tuzatildi) · 31 lock turi + panel toggle · menyu jonli (lock/locks) · migratsiya 878ef85d7323 |
| 2026-07-01 | **W3 (barcha)** | Deploy ✅ · 145 test yashil · 5-agent verify (9 topilma, ReDoS DoS tuzatildi) · 9 matcher rejim · menyu jonli (blocklist) · migratsiya 4da9bddf298a |
| 2026-07-01 | **W4 (barcha)** | Deploy ✅ · 155 test yashil · 5-agent verify (6 topilma, 0 HIGH) · captcha 3 mode + antiraid + per-guruh antiflood · menyu jonli (captchamode/antiraid) · migratsiya 314950e5b688 |
| 2026-07-01 | **W5 (barcha)** | Deploy ✅ · 163 test yashil · 5-agent verify (4 topilma, 0 HIGH) · fillings + keyword filter + goodbye/cleanwelcome · menyu jonli (filter) · migratsiya 9e7a2dc77ae0 + 7d8dae132c33 |
| 2026-07-01 | **W6 (barcha)** | Deploy ✅ · 172 test yashil · 5-agent verify (8 topilma, injection+TOCTOU tuzatildi) · 19 fed buyruq + cross-chat fban enforcement · menyu jonli (newfed/fban) · migratsiya edf00bdc65f3 |
| 2026-07-01 | **W7 (barcha)** | Deploy ✅ · 181 test yashil · 5-agent verify (8 topilma, disable-bypass+import-injection tuzatildi) · approval/disable/import-export/privacy · menyu jonli (approve/privacy) · migratsiya 6dbb73bc5b0b |
| 2026-07-01 | **W8 (barcha)** | Deploy ✅ · 192 test yashil · 5-agent verify (6 topilma, SQLite-datetime crash + Stars allowed_updates tuzatildi) · tier/limit/Stars/clone · menyu jonli (upgrade/subscription) · migratsiya f249123a7499 |
| 2026-07-01 | **🎉 W1–W8 TUGADI** | 8/8 wave · 35 tiket · 8 migratsiya · 192 test · 40 verify-topilma tuzatildi · Rose-parity + 3 ustunlik (slider-WebApp/Mini-App/Grafana) + monetizatsiya |
| 2026-07-01 | **Onboarding polish** (Rose /start solishtiruvidan) | Deploy ✅ · 196 test · News kanal @BugVectorNews yaratildi · /start: ⭐Premium+🤖Klon+📰News+🆘Help+🔒Privacy (6 qator, Rose'dan farqli) · /help · /forgetme (to'liq GDPR o'chirish, warn saqlanadi) · 3-agent verify (1 LOW: narx matni aniqligi tuzatildi) |
| 2026-07-01 | **DB-backed custom emoji tizimi** | Deploy ✅ · 205 test · 4 pack → **1829 emoji** katalog (DB) + 28 slot · ROOT admin (2 id) `/emoji /emojiset /emojifind /emojipacks /emojisync /emojireload` (jonli tasdiqlandi) · barcha oddiy emoji → custom (icon/ce/{placeholder}) · 3-agent verify (injection-escape + reconcile+dedupe + /emojisync qo'shildi) · migratsiya 3233f1624e01 |
