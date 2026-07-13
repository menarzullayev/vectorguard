# Rose/Marie tahlili — VectorGuard uchun ilhom va kamchiliklar

> **Manba:** [@MarieNews](https://t.me/MarieNews) — Rose (@MissRose_bot) va uning ajdodi
> Marie botining rasmiy news kanali. Egasi/muallif: **Paul Larsen** (`@PaulSonOfLars`).
> **Maqsad:** Rose'ning yetuk moderatsiya-bot sifatidagi taraqqiyotidan o'rganish, o'z
> kamchiliklarimizni to'g'rilash.
>
> **Kanal:** 260,685 a'zo · jami ~**424 ta xabar** (eng so'nggi id=424, 2026-06-14).
> Tahlil MCP (telegram-user) orqali RAW xabarlarni o'qib qilingan.

Tahlil batchlarga bo'lingan:
- **Batch 1 — xabar #1–49** (2018-02 → 2018-09): Marie tug'ilishi → Rose launchi. ✅ Quyida.
- Batch 2 — #50–100: (keyingi bosqichda)
- Batch 3 — #100–150: (keyingi bosqichda)

---

## BATCH 1 — Marie tug'ilishi → Rose launchi (#1–49)

**Sana oralig'i:** 2018-02-01 → 2018-09-14 (~7.5 oy) · **49 ta xabar** (#1–3 service).
Bu — bir dasturchining "build in public" changelogi: Marie botining ishga tushishidan
1.2M foydalanuvchigacha o'sishi va Go-da qayta yozilgan vorisi **Rose** ga o'tishi.

### Xabarlar (verbatim, xronologik)

**#1–3** — service: kanal yaratildi (2018-02-01), foto o'rnatildi, nom "Marie News".

**#4 · asos post · 18,895 ko'rish · 436 reaksiya (eng yuqori):**
> Hey! This is the channel for all things Marie related. New features, known bugs, etc will all be posted here!

**#5 · bugfix:**
> To start off, I realise I broke some note saving yday - that's now been fixed, hope it wasnt too much of an issue for anyone!

**#6 · changelog:**
> Pushed a few commits for bug fixes and minor feature expansions (warn filters can now be multiple words long, bios are limited to 1024 characters, to avoid overflows)

**#7 · roadmap teaser:**
> Yesterday was a massive bugfix day, caught lots of new edge cases. Currently working on a /settings command, to group all your groups' settings into one, as well as a report feature to keep your admins alerted. Will hopefully push later today!

**#8 · milestone 25k:**
> Also, hit 25k users! 🎉 😁

**#9 · feature — @admin report tag:**
> Just launched the @admin tag, to help administrators moderate their groups - replying to a message with @admin will forward it to all the group admins. Please note that it's only available for non-admin users! It can be easily disabled with /reports off, as can individual report settings.

**#10 · feature — /settings:**
> I've also added a helpful /settings button which sends you all of the chats settings!

**#11 · security — sed abuse:**
> Some people have been complaining about sed commands allowing anyone to make Marie say anything - so I've implemented a check to stop that from happening in most situations.

**#12 · bugfix ro'yxati:**
> Few bug fixes today: Fixed 'unknown' usernames; 0-length filter bug (buttons in filters); sed s// bug (GNU sed behaviour); admin-check optimisations (fewer network calls); avoid rate-limiting on /settings & /help button spam.

**#13 · changelog:**
> New report format for public supergroups (like group butler); cleaned /welcome & /goodbye (show current buttons); button line control (`:same`); activated `!` commands as well as `/`.

**#14 · milestone 38k / 830 chats:**
> Oh and, we now have 38k users and have been in 830 chats!

**#15 · feature — /disable:**
> Just added the /disable function. It allows you to disable a subset of commands which you might find annoying, due to your users spamming them, or you just not wanting to see them. Check /help for more information!

**#16 · MAJOR feature — Log channels:**
> And in todays news... I present to you - **Log channels**! Do you like group butler's log channels, and wish Marie had them too? Well, now she does! ... they're setup the same way as group butler's ... Make sure to join @MarieSupport for help, and @MarieNews if you just want the highlights.

**#17 · bugfix (Telegram X markdown links).**
**#18 · incident:** "Telegram issues in Europe mean that Marie might be acting strangely, sorry..."
**#19 · resolved (17 daqiqada):** "She's back!"

**#20 · feature — Blacklists:**
> I've added a new feature - **blacklists**! This will allow group admins to automate straight up deleting any messages that contain undesired triggers ... Check /help for information about how to setup blacklists.

**#21 · milestone 75k** (+ rahmat, feature request/bug report'ga chaqiruv).
**#22 · incident post-mortem** (EU outage).
**#23 · milestone 100k:** "Have just hit 100k users on Marie! Glad everyone is enjoying my work :)"

**#24 · rejalashtirilgan downtime (oldindan ogohlantirish):**
> Hey everyone - just to let you know, there's gonna be a small downtime at 3pm UTC. Digital ocean are rebooting some droplets ... Should take about 10 minutes max ...

**#25 · incident post-mortem** (Telegram EU power outage).

**#26 · roadmap — translations/crowdsource** (180k users):
> With 180k users, people are bound to be asking for features ... a lot of people have been asking for translations! ... I'll post a Google form ... setup some crowdsource project for everyone to contribute their translations.

**#27 · milestone 200k** (+ "back from holiday, implementing backlog").

**#28 · changelog — /tban, locks, /welcome:**
> /tban, or /tempban x(m/h/d) allows you to ban a user for x amount of time. eg: /tban @user 2d ... You can now **lock games and forwards**! /welcome now shows a markdown formatted version ... fixed a bug where some users got -1 warns ...

**#29 · perf — caching refactor.**
**#30 · perf — optimisation (log channels, antiflood, command disabling).**

**#31 · COMMUNITY POLL (dizayn qarori, @vote orqali):**
> Should the /disable command stop users AND admins from using a command, or just users?
> Just users – 65 (**87%**) · Users and admins – 10 (13%) · 75 ovoz.

**#32 · milestone 300k.**
**#33 · incident + web_page link** (Telegram twitter status, 25,416 ko'rish).
**#34 · recovery:** "Bot api back up, Marie is catching up on the thousands of messages..."
**#35 · resolved:** "Finally caught up!"
**#36–38 · rejalashtirilgan maintenance** (start → recovery → wrap-up).
**#39 · milestone 500k.**
**#40 · milestone 750k.**
**#41 · incident** (Telegram outage, catching up).
**#42 · incident** (DigitalOcean network maintenance — "I wasn't notified about this and can't do anything").

**#43 · milestone 1,000,000 users!**

**#44 · 1M `/stats` DAMP (Marie botidan forward — mature bot NIMANI o'lchaydi):**
> 10360 blacklist triggers / 638 chats · 15759 filters / 1906 chats · 1395 disabled items / 418 chats · 420 gbanned users · 217 log channels · 11970 notes / 1721 chats · 1492 chats with rules · 1000000 users / 9985 chats · 27695 warns / 1755 chats · 1525 warn filters / 398 chats.

**#45 · feature — /gdpr (maxfiylik):**
> I've added the /gdpr command. This will clear your bio, about, chat list, and id from the Marie database. Warns, floods, and gbans remain (public interest task, right of erasure doesn't apply).

**#46 · donation + yangi bot teaser (1.2M users, 26,607 ko'rish — eng yuqori):**
> ... Marie is completely free to use, and I get no income from it ... I'm just a student ... please consider donating at paypal.me/PaulSonOfLars ... I've got some exciting news coming soon on a **brand new bot, written from the ground up** ... all of Marie's best features, with more customisation, speed, and of course; some new sass!

**#47 · ROSE LAUNCH (Go rewrite):**
> Introducing... **@MissRose_bot** ! Written in go, fully concurrent, running on a better server and without all the legacy code that was beginning to slow down Marie. I've implemented most of Marie's best features and optimised them ... join @RoseSupport if you have any bugs/feature requests :)

**#48 · Rose feature — super-blacklists + FEDERATIONS:**
> Blacklists are now super powered; you can make them match full, unknown words by using the `*` sign ... choose to **warn, ban, kick, or mute** a user when they use blacklisted words. I've also added a brand new feature called **federations**! ... add the groups to the federation, use the **/fban** command, and they'll be banned from all your chats! ... like your own, personal gban.

**#49 · Marie→Rose migratsiya (spam hujumi):**
> Marie is currently being attacked by spammers. If you're unhappy with the current performance, I recommend moving to @MissRose_bot instead - she's built to withstand spam...

### Patternlar (batch 1)

- **Feature-announce shabloni:** hook → sodda tushuntirish → **misol** → `/help` → support-guruh + "bug bo'lsa ayting".
- **Incident 3-beat:** "acting up + sabab" → "catching up on messages" → "back!/caught up!". Tashqi aybni tan olish (Telegram EU / DigitalOcean), uzr, rejalashtirilganini oldindan e'lon.
- **Milestone narvoni:** 25k→38k→75k→100k→180k→200k→300k→500k→750k→1M→1.2M (~5.5 oyda). Har safar userlarga rahmat.
- **Community poll** dizayn qarorlari uchun.
- **Bitta yumshoq donation** (agressiv emas), "student" ohangi.
- **Ohang:** birinchi shaxs, iliq, o'z-o'zini kamsituvchi, botni "she/Marie" deb atash.

---

## VectorGuard LINZASI — Feature Parity xaritasi

Rose 2018-da qurgan narsalar aynan bizning yo'nalishimiz. Solishtirish:

| Rose/Marie xususiyati | VectorGuard holati |
|---|---|
| Blacklist (#20, #48 super) | ✅ Bor (word-boundary) — Rose'da `*` wildcard + warn/ban/kick/mute javob **bizda yo'q** |
| Notes/#trigger (#44: 11,970) | ✅ Bor |
| `/tban` tempban (#28) | ✅ Bor |
| Warns + eskalatsiya (#28) | ✅ Bor |
| Welcome format/media (#28) | ✅ Bor (media) |
| **`@admin` report tag (#9)** | ❌ **YO'Q — eng oson g'alaba** |
| **`/disable <cmd>` (#15)** | ❌ **YO'Q** |
| **Log channel (#16)** | ⚠️ DB modlog tanladik; ixtiyoriy kanal **yo'q** |
| **Federation / `/fban` (#48)** | ⏸️ Kechiktirildi — Rose buni anti-spam **yadrosi** deydi |
| **Locks (games/forwards/media) (#28)** | ⚠️ Faqat link filtri (to'liq locks yo'q) |
| **`/gdpr` (#45)** | ❌ Yo'q (kelajak) |
| Global ban / gban (#44: 420) | ⏸️ Federation bilan kechiktirildi |
| Analytics /stats damp (#44) | ✅ Bizniki boyroq (Grafana+digest) |

**Xulosa:** yadro Rose bilan teng. **4 aniq bo'shliq:** `@admin` report tag · `/disable` ·
log channel opsiyasi · federation/gban. Plus blacklist'ga **javob turi** (warn/ban/kick/mute)
va **wildcard** qo'shish.

## Communication playbook (biz ko'chirishimiz kerak)

Rose'ning kanali — model. VectorGuard uchun **news kanal** ochib:
1. Feature e'lon (hook + misol + support + "bug ayting").
2. Incident shaffofligi (3-beat, tashqi aybni tan olish).
3. Milestone bayram (o'sish + rahmat) — bizning analytics/digest bilan tabiiy bog'lanadi.
4. Community poll (dizayn qarorlari).
5. Bitta yumshoq monetizatsiya (agressiv emas).

## Tuzatiladigan kamchiliklar (prioritet)

1. **`@admin` report tag** — reply `@admin` → adminlarga forward. Yuqori qiymat, past effort. **Eng oson.**
2. **`/disable <command>`** — guruh bo'yicha buyruq o'chirish.
3. **Blacklist javob turi** — hozir faqat delete; warn/ban/kick/mute variantlari (#48) + `*` wildcard.
4. **To'liq locks** — link'dan tashqari games/forwards/media/sticker.
5. **Log channel opsiyasi** — DB modlog'ga qo'shimcha (Rose'da bor).
6. **Federation** — spam real muammo bo'lsa (Rose yadrosi).

---

## BATCH 2 — "Rose hokimiyatni oladi" (#49–100)

**Sana oralig'i:** 2018-09-14 → 2019-06-02 · **51 ta xabar** (#50 export'da YO'Q) ·
muallif hammasi Paul Larsen. Bu davr: **Marie→Rose migratsiyasi** amalga oshiriladi,
**internationalizatsiya** (crowdin, ~20 til) asosiy faoliyatga aylanadi, va **federations**
Rose'ning bosh differentsiatoriga (moat) aylanadi.

### Kalit postlar (verbatim)

**#54 · 2018-11-29 · 55,991 ko'rish · 168 forward (batchda eng yuqori) — "Nega Go'da qayta yozdik" manifesti:**
> Marie was never built for hundreds of thousands of users. Originally, I built her for a small group chat of about 600 people. Now, she's at over 2.5 million users, in 24 thousand chats ... Marie was NOT built to scale - she's built in python, full of database access locks, as well as the GIL stopping any real concurrency ... I've worked on @MissRose_bot. A brand new bot ... all in golang - giving her great concurrency ... now at about 600 thousand users ... I have no plans to discontinue Marie ... However I do actively encourage you to switch to @MissRose_bot if you can.

**#79 · 2019-03-15 · Federation subscriptions (Rose MOAT'i):**
> I've released a new feature: **federation subscriptions**! ... it is now possible to subscribe to other federations, and inherit all their bans. An example use case ... subscribe your federation to an **anti-spambot federation** ... keep the power of fedbans across your chats, yet still avoid spambots as if you were subscribed to the other fed!

**#92 · 2019-05-15 · 80 forward — Fillings/placeholders (rich templating):**
> A lot of people have been requesting to be able to use fillings in **notes, filters, and rules**, not just in welcome messages. That's now possible ... new filling; **{preview}** ... supported fillings: {first} {last} {fullname} {username} {mention} {id} {chatname} {rules} {preview}

### Rose'ning YANGI xususiyatlari (to'liq timeline, har biri post id bilan)

| Post | Xususiyat/buyruq |
|---|---|
| #51 | Log channels (Rose'ga) |
| #55 | **Command disabling** (`/disable`) — "due to popular demand" |
| #57–58 | Yangi i18n string mexanizmi + **crowdin** tarjima pipeline |
| #66 | **`tban`/`tmute` blacklist action mode** (blacklist trigger → vaqtinchalik ban/mute) |
| #72 | Human-check button fix (mute'langan o'zini unmute qila olmaydi) + ko'proq pin opsiyalari |
| #78 | Federation logni kanalga (`/setfedlog`) + **welcome-mute text sozlash** |
| #79 | **Federation subscriptions** (boshqa fed banlarini meros olish) — MAJOR |
| #81 | `/connect` yaxshilash + **`/fbanlist csv`** eksport/import |
| #83 | **Chat settings import/export** (notes+filters) + button-storage rework (3M user) |
| #84 | **`/lock poll`** (poll locking) |
| #86 | Fed-delete tasdiq tugmasi + `/lock` plural qabul qiladi |
| #87 | fedban eksport formatlar: **csv/json/human** |
| #88 | **`/fbanstat`** — user qaysi fedlarda banlanganini so'rash |
| #92 | **Fillings** notes/filters/rules'da + `{preview}` |
| #98–99 | **`/lock button`** (inline/forward button-link bloklash, URL whitelist) + blacklist button-text/URL'ga ham ishlaydi |

### Internationalizatsiya (batchning ~40%)

Crowdin volontyor pipeline (#56–58, "rose isnt open source"). ~6 oyda ~20 til: Spanish,
Dutch, Indonesian, Italian, Khmer, Turkish, Tamil, German, Persian, Malayalam, Argentinian/
Uruguay Spanish, Brazilian Portuguese, French, Hebrew, Traditional Chinese, Albanian, Russian,
Arabic, Polish. **Sifat-gate:** <75% to'ldirilgan tillar o'chiriladi (#85/#87), 90%'da qaytariladi,
public "list of shame" bilan bosim (#82). Progress dampi (#76): Indonesian 98%, German/Chinese-Trad 96%, Arabic 42%, Hindi 19%...

### O'sish (verbatim)

Marie **2M** (#52) → 2.5M/24k chats (#54). Rose **~600k** (#54, launch) → **3M** (#83) → **4M** (#97) —
~6 oyda 6–7x. Doc sayti: **MissRose.org** ishga tushdi (#97, admin Kyle/@Bloodlvst — "/help but on steroids").

### Incident naqshi (yetuklashgan)

Ikki asosiy sinf: **infra/Scaleway** outage'lari (#61/62, #68/69, #93/94/95) va **spam/DDoS**
(#60 sed-DDoS → sed butunlay o'chirildi, #73/74). Naqsh: muammo post → provider status-page link
(status.scaleway.com) → **"ma'lumot yo'qolmaydi" ishonchi** (#94) → "back up". #73 inson tomonini
ko'rsatadi (outage'da spam qilmang, "I'm a human too"). Monetizatsiya: **YO'Q** (bu davrda donation posti yo'q).

### Community co-development

**#90 poll** — fed chat-list buyrug'i uchun 3 ta **maxfiylik-hisobli** variant (public-only / hide-private /
umuman ro'yxat yo'q) — feature qurishdan OLDIN jamoadan so'radi. Ko'p xususiyat nomma-nom kreditlanadi
(Ayra, Sebastian/Seb, Andrea, Kyle) — haqiqiy volontyor/tester jamoasi.

### VectorGuard uchun YANGI saboqlar (Batch 2)

Batch 2 to'rt narsani kuchli ta'kidlaydi (bizda yo'q yoki zaif):

1. **🔑 FEDERATION + SUBSCRIPTIONS = Rose'ning haqiqiy MOAT'i.** Bu network-effect: qancha ko'p chat
   ishlatsa, shuncha qimmatli; kichik chatlar **anti-spambot fed**'ga obuna bo'lib himoyalanadi. Biz
   buni kechiktirgandik — Batch 2 ko'rsatadiki, bu **oddiy feature emas, biznes-strategiya**.
2. **Rich fillings/placeholders** — `{first}{last}{fullname}{username}{mention}{id}{chatname}{rules}{preview}`
   notes/filters/rules/welcome hammasida. Bizda faqat welcome'da mention. **Bo'shliq.**
3. **Import/export** (settings/notes/filters/fedban — csv/json) — lock-in qo'rquvini kamaytiradi, backup/migratsiya osonlashadi. Bizda yo'q. **Yaxshi g'oya.**
4. **Granular locks** — `/lock poll`, **`/lock button`** (button-link spam eng ko'p tarqalgan!), plurals.
   Bizda faqat link filtri. **Button-lock — anti-spam oltini.**

**Yangilangan feature-parity (Batch 2 qo'shimchasi):**

| Rose xususiyati | VectorGuard |
|---|---|
| Blacklist action modes (warn/ban/kick/mute/tban/tmute) #66 | ⚠️ Bizda faqat delete |
| Federation + subscriptions + `/fbanstat` #79/88 | ❌ Kechiktirildi — **eng katta moat** |
| Fillings notes/filters/rules'da #92 | ⚠️ Faqat welcome mention |
| Import/export settings #83 | ❌ Yo'q |
| `/lock button` (button-link) #98 | ❌ Yo'q — spam uchun muhim |
| `/lock poll`, plurals #84/86 | ❌ Yo'q |
| Command disabling #55 | ❌ Yo'q (Batch 1'da ham qayd etilgan) |
| Crowdin i18n (~20 til) #57 | ⚠️ Bizda 3 til (uz/ru/en), hardcoded |
| MissRose.org doc sayti #97 | ⚠️ Bizda docs/ (markdown), sayt yo'q |

**Yangilangan prioritet (Batch 1+2 birlashtirilgan):**
1. **`@admin` report tag** (Batch 1) — eng oson g'alaba.
2. **Blacklist action modes** — hozir delete; warn/ban/kick/mute/tban/tmute + `*` wildcard.
3. **`/lock button` + to'liq locks** — button-link spam (Rose bunga alohida e'tibor beradi).
4. **Rich fillings** — welcome/rules/notes'da to'liq placeholder to'plami.
5. **Federation + subscriptions** — Rose'ning MOAT'i; spam jiddiylashsa eng yuqori strategik qiymat.
6. **Import/export** — settings/notes backup.
7. **`/disable <cmd>`**, log channel opsiyasi (Batch 1).

---

## BATCH 3 — Rose'ning to'liq yetuklashuvi (#95–424, 2019–2026)

**Qamrov:** ~324 xabar, 2019-05 → 2026-06 (7 yil). 4 sub-batch (3A #95–200, 3B #198–300,
3C #301–400, 3D #401–424) parallel extract qilindi. Muallif asosan **Paul Larsen** (solo dev),
incident/ops postlarida **Kyle, Andrea, Sebastian, Taylor** co-posterlar. 7 yillik davr —
post-per-post emas, **tema bo'yicha** tashkil qilingan.

### 📈 O'sish narvoni (butun tarix)

| Sana | Milestone |
|---|---|
| 2019-05 | 4M user (#97) |
| 2019-06 | Rose Marie'ni ortda qoldirdi (#103) |
| 2019-11 | **10M** (#155) |
| 2020-02 | **15M / 150k chat, <20% CPU** (#190) |
| 2020-07 | 30M (#225) |
| 2020-09 | 40M / 500k chat (#232) |
| 2020-12 | **60M / 760k chat, 300+ msg/sek, 27M msg/kun** (#247) |
| 2021-05 | **100M / 1.4M chat** (#285) |
| 2021-11 | 200M / 2.6M chat, 46M MAU (#303) |
| 2023-01 | **400M / 9M chat, ~10% Telegram MAU** (#354) |
| 2023-07 | 500M (#361) · 2024-01 | 600M (#374) |
| 2026-04 | 🎉 **1 MILLIARD total user** (#420) |

Marie precursor 2017 → Rose launch 2018 → Custom instances 2024 → **1B user 2026**.

### 🛠 Feature evolyutsiyasi (tema bo'yicha, VectorGuard linzasi bilan)

**Captcha & anti-raid (biz uchun eng muhim — bizda slider bor):**
- **Math CAPTCHA** (#224, 2020), button-captcha, **text2 captcha** (tartibli belgi tanlash, #356)
- **Welcome kicks** — button bosmagan userni auto-kick (#219)
- **Raid mode / `/antiraid`** (#323) + **`/autoantiraid`** (join spike'da avtomatik, #328)
- **🔑 Join Request CAPTCHA** (#379–384, 2024) — invite-link + PM captcha, hatto botga yozmagan userlar uchun; qaytgan userlarni auto-approve. **Rose'ning kuchli anti-raid quroli.**
- **One-time WebApp group verification** (#415) — yangi guruh Rose'ni faollashtirishdan oldin WebApp orqali tasdiqlaydi

**Locks (granular — bizda faqat link filtri):** dice, dart, inline, album, comment, anonchannel, spoiler, story/forwardstory, emoji/emojionly/emojicustom, stickerpremium/stickeranimated, cyrillic, cjk, externalreply, botlink, **guestbot** (#421), **reaction/outsidereaction** (#422), checklist, cashtags, zalgo. Plus `/lock all`, invitelink lock, plural qabul, custom actions (`/lock invitelink ### reason {ban}`).

**Blocklists (bizda word-boundary bor, lekin oddiy):** fayl nomi (`*.zip`), unicode/weird-font (𝐦𝐨𝐧𝐞𝐲), **lookalike/confusable** (bot/вот/b0t #408), `**` glob (ko'p so'z), `prefix:`/`exact:` matching, per-item custom mode (`{tban 6h}`), custom emoji blocklists, button text/URL. Action turlari: warn/ban/kick/mute/tban/tmute/{sban}/{del}.

**Federations (Rose MOAT'i):** subscriptions, transfers (`/fedtransfer`), `/fbanstat`/`/fstat` (faqat real ban), `/fedreason`, `/quietfed`, csv/json/minicsv export, kanal join fed, **cap 20 fed/user** (abuse oldini), fed language.

**Admin & UX:** granular TG-permission hurmat (#138, `legacyadmin` escape), anonymous admin support, **Topics support** (#351), private/admin-only notes (`{admin}`), approval tizimi (`/approve`), **rich fillings** ({first}{last}{fullname}{username}{mention}{id}{chatname}{rules}{preview}{private}{protect}{nonotif}{command}), **Clean Service** + **Clean Commands** modullari, import/export (kategoriya-scoped), `/privacy` (GDPR export/delete), markdown v2 (spoiler/underline/strikethrough/codeblock/quotes), button styles (`buttonurl#success`).

### 💰 MONETIZATSIYA YOYI (eng muhim strategik saboq)

Rose'ning biznes-modeli **bosqichma-bosqich** rivojlandi — bu VectorGuard uchun **yo'l xaritasi**:

1. **Faqat donation** (2018–2021): PayPal + **GitHub Sponsors** (#167). Xarajat doim ~2× donation (#312: server £200/oy kerak, £120 keladi).
2. **Diversifikatsiya** (2023): **crypto** (BTC/ETH/XRP #360) + **Tribute** in-Telegram donation (#367).
3. **Sponsorlik** (2024): **$WIF/Dogwifhat** memecoin community Rose+clone rivojlanishini moliyaladi (profil branding evaziga, #377).
4. **🔑 PAID PRODUKT — Custom Instances / `@RoseClone_bot`** (2024, #395): white-label bot (custom nom/rasm + yuqori limitlar + echo/broadcast/scheduled/repeated). Telegram **Stars** bilan (~2500 stars/$50, #399).
5. **OBUNA TIERLAR** (2026, #419): **Rose Core $10/oy** (5/10/20 guruh, yuqori limit, broadcast/echo/scheduled) + **Rose Premium $50/oy** (ko'proq guruh + premium support). believablebots.io = clone brendi.

**Kalit qoida:** yadro (moderatsiya) BEPUL qoldi; monetizatsiya **white-label clone/instance** orqali. Bu aynan bizning [[tgplatform-project]] multi-tenant SaaS yo'nalishi!

### ⚙️ Operatsiya & incident naqshlari

- Server sayohati: Scaleway → **DigitalOcean** (#158) → **Hetzner** (#412) — har safar ishonchlilik uchun. **Zero-downtime migratsiyaga** erishdi (#390).
- **Graceful degradation:** navbatdagi update'larni tashlash (104k, 500k msg drop), maintenance mode (faqat `/start`).
- Telegram-side outage'lar DOIM — "not much to be done, wait for telegram". Strikethrough bilan "resolved" edit.
- Support group → channel (burnout, #170); named backup posterlar (Kyle/Andrea).
- Reputation: Telegram xato "scam"/"copyright" flag'lari (#329/#335) — kontestlab tiklandi.

### 2025–2026 frontier (Rose bugun qayerda)

**Bot-to-bot / AI moderatsiya:** boshqa botlar xabarini ko'rish/o'chirish (#421), `bot2bot off/admin/all` control (#422), **guest-bot lock** ("spammerlar tez orada ishlatadi"). Telegram platform yangiliklarini **kunlar ichida** qo'llab-quvvatlash (Managed Bots, Premium Emoji, button styles, checklists).

---

## 🎯 YAKUNIY XULOSA — VectorGuard uchun to'liq feature-parity va strategiya

### Feature-parity (Rose 7 yil vs VectorGuard bugun)

| Kategoriya | Rose | VectorGuard |
|---|---|---|
| Slider/WebApp captcha | ⚠️ Button/math/text captcha | ✅ **Slider WebApp (Rose'da yo'q — bizda ustun!)** |
| Join-request flow | ✅ (2024) | ✅ **Bizda 2026'dan boshida bor** |
| Mini App dashboard | ⚠️ Web dashboard (missrose.org) | ✅ **Telegram Mini App (Rose'da bunday emas)** |
| Mod buyruqlar (ban/mute/kick/warn/tban) | ✅ | ✅ |
| Blacklist | ✅ Juda ilg'or (lookalike/glob/unicode) | ⚠️ Word-boundary (oddiy) |
| Notes/#trigger | ✅ + rich fillings | ⚠️ Faqat oddiy |
| Locks | ✅ ~25 tur | ⚠️ Faqat link filtri |
| **Federations** | ✅ MOAT | ❌ Kechiktirildi |
| Approval tizimi | ✅ | ❌ |
| Raid mode / autoantiraid | ✅ | ❌ (bizda anti-flood bor) |
| Topics support | ✅ | ❌ |
| Import/export | ✅ | ❌ |
| `@admin` report tag | ✅ | ❌ |
| Analytics/Grafana | ⚠️ | ✅ **Bizda ustun (Grafana+digest)** |
| **Monetizatsiya** | ✅ Free + Core $10/Premium $50 + clones | ❌ Yo'q — **eng katta strategik bo'shliq** |

### 3 ta eng katta strategik xulosa

1. **🔑 MONETIZATSIYA MODELI ISBOTLANGAN va bizga to'g'ri keladi.** Rose: yadro bepul + **white-label clone obuna** ($10–50/oy, Telegram Stars). Bu aynan [[tgplatform-project]] multi-tenant SaaS. VectorGuard 1 milliard-userli Rose bilan **breadth'da** raqobatlasha olmaydi — lekin **reliability (dedicated infra per-client)** va **fokus niche**da yutishi mumkin. Ironiya: Rose clone'larni AYNAN reliability muammosini hal qilish uchun sotadi.

2. **Bizda 3 ta ustunlik bor:** (a) **slider WebApp captcha** (Rose'da yo'q — button/math), (b) **Telegram Mini App dashboard** (Rose web-only), (c) **Grafana analytics**. Bularni kuchaytirish kerak.

3. **Anti-spam abadiy poyga.** Rose 2025–26 frontier: guest-bot lock, bot-to-bot control, lookalike matching. Bizning bo'shliqlar (prioritet): **join-request captcha** (bor!) → **@admin report tag** → **rich fillings** → **blocklist evolyutsiyasi** (lookalike/glob) → **federations** → **granular locks** → **approval tizimi** → **monetizatsiya (clone/tier)**.

---

# 2-QISM: Rose Docs — To'liq imkoniyat reference (missrose.org/docs)

> Butun docs (~50 sahifa) 6 parallel subagent bilan extract qilindi. Bu — **implementatsiya
> checklist'i**. Status: ✅ bizda bor · ⚠️ qisman/farqli · ❌ yo'q.

## Basics & Connections
| Rose buyrug'i | Nima | VectorGuard |
|---|---|---|
| `/connect <id/@user>`, `/disconnect`, `/reconnect`, `/connection` | PM'dan guruhni ulash (oxirgi 5 eslab qoladi) | ❌ (bizda Mini App panel) |
| `/id`, `/id @user`, `/id`(reply) | User/guruh ID | ❌ |
| `/info <@user/id>` | User info + fed-ban holati | ❌ |
| `/setlang <code>` (31 til) | Guruh tili | ⚠️ (panelda bor, buyruq yo'q) |
| `/setrules`, `/rules`, `/resetrules` | Qoidalar | ✅ |
| `/privaterules on/off` | Qoidalarni PM'ga yuborish | ❌ |
| `/setrulesbutton`, `/resetrulesbutton` | Qoidalar tugma nomi | ❌ |

**Konvensiyalar:** prefix `/ ! .`; toggle `on/yes/true` = `off/no/false`; vaqt `Xm/Xh/Xd/Xw`; nishon reply yoki @user yoki ID.

## Moderation
| Rose buyrug'i | VectorGuard |
|---|---|
| `/ban /tban /dban /sban /unban` | ✅ (dban/sban ⚠️) |
| `/mute /tmute /dmute /smute /unmute` | ✅ (dmute/smute ⚠️) |
| `/kick /dkick /skick` | ✅ (dkick/skick ⚠️) |
| `/warn /dwarn /swarn /warns /rmwarn /resetwarn` | ✅ warn/unwarn (d/s ⚠️) |
| `/setwarnlimit /setwarnmode /setwarntime` (kick/ban/tban/mute/tmute) | ⚠️ (config, buyruq emas) |
| `/promote /demote /adminlist /admincache /adminerror /anonadmin` | ❌ |
| **`/approve /unapprove /approval /approved /unapproveall`** (avtomatik amallardan immunitet) | ❌ |
| **`/disable /enable /disabled /disableable /disabledel /disableadmin`** (20 buyruq) | ❌ |
| **Log channels:** `/setlog /unsetlog /logchannel /log /nolog /logcategories` (6 kategoriya) | ⚠️ (bizda DB modlog) |
| **Pins:** `/pin /pin loud /permapin /unpin /unpinall /antichannelpin /cleanlinked` | ❌ |
| **Purge:** `/del /purge /purge N /spurge /purgefrom /purgeto` | ✅ /del /purge (spurge/from/to ⚠️) |
| **`/report` + `@admin`/`@admins`** report tag | ❌ |

**Admin-model:** TG native huquqlarni buyruqlarga map qiladi (Ban Users→ban/mute/kick, Delete→del/purge, ...). Promote faqat o'zidagi huquqlarni beradi minus "Add Admins" (escalation oldini).

## Anti-spam (eng katta bo'shliq)
| Rose | Nima | VectorGuard |
|---|---|---|
| **Antiflood:** `/setflood N`, `/setfloodtimer N Xs`, `/setfloodmode`, `/clearflood`, `/flood` | count + timed flood, action ban/mute/kick/tban/tmute | ⚠️ (bizda flood bor, buyruq/config yo'q) |
| **Antiraid:** `/antiraid [dur]`, `/autoantiraid N`, `/raidtime`, `/raidactiontime` | mass-join → temp-ban (default 6h/1h) | ❌ |
| **CAPTCHA:** `/captcha`, `/captchamode` (**button/text/math/text2**), `/captchakick(time)`, `/captchamutetime`, `/captcharules`, `/setcaptchatext` | join'da tekshiruv | ✅ **slider (Rose'da yo'q!)** — lekin bizda 1 tur |
| **Locks (~50 tur):** `/lock /unlock /locks /locktypes /lockwarns` + `### reason {mode}` + allowlist (`stickerpack:`/`emojipack:`) | quyida | ❌ (faqat link filtri) |
| **Blocklists:** `/addblocklist /rmblocklist /blocklist /blocklistmode /blocklistdelete` | glob + matcher + mode | ⚠️ (word-boundary bor, glob/matcher yo'q) |

**~50 LOCK TURI:** all, album, anonchannel, audio, bot, botlink, button, cashtag, checklist, cjk, command, comment, contact, cyrillic, document, email, emoji, emojicustom, emojigame, emojionly, externalreply, forward, forwarduser, forwardbot, forwardchannel, forwardstory, game, gif, guestbot, inline, invitelink, location, outsidereaction, phone, photo, poll, reaction, rtl, spoiler, sticker, stickeranimated, stickerpremium, text, url, video, videonote, voice, zalgo.

**Blocklist matcherlar:** `?`(1 belgi) `*`(0+ non-space) `**`(space bilan) `\`(escape) · `prefix:` `exact:` **`lookalike:`**(bot/вот/b0t) `file:*.pdf` `name:` `username:` `stickerpack:` `forward:` `inline:` · per-item `{ban}{kick}{mute}{warn}{del}{tban 2w}{skick}`. Modelar: nothing(default)/warn/kick/ban/tban/mute/tmute. **Locks blocklist'dan ustun.**

## Federations (Rose MOAT'i) — bizda ❌
`/newfed /renamefed /delfed /fedinfo /fedadmins /chatfed /myfeds /joinfed /leavefed /fban /unfban /fbanlist [csv/minicsv/json] /importfbans /fedpromote /feddemote /feddemoteme /fedreason /fednotif /quietfed /setfedlog /unsetfedlog` + **subscriptions** `/subfed /unsubfed /fedsubs` (max 5 — anti-spambot fedga obuna → banlarni meros) + `/fedstat /fbanstat`. Network-effect: 1 ban → barcha ulangan guruhlar.

## Content: Filters, Notes, Formatting, Greetings, Echo
| Rose | VectorGuard |
|---|---|
| **Filters:** `/filter /stop /stopall /filters` + multi-add `(a,b,c)` + `prefix:`/`exact:` + `{command}` (slash-buyruq sifatida!) | ⚠️ (bizda #trigger note, /filter yo'q) |
| **Notes:** `/save /get /notes /clear /clearall` + `#trigger` + `/privatenotes` + `{repeat 6h}` + note-link `[x](buttonurl://#note)` | ✅ (private/repeat/link ❌) |
| **Formatting:** bold/italic/underline/strikethrough/spoiler/code/quote/expandable-quote + button `buttonurl://` `:same` `#success`(style) + random `%%%` | ⚠️ (HTML bor, fillings/button-builder yo'q) |
| **Fillings (~20):** `{first}{last}{fullname}{username}{mention}{id}{chatname}{rules}{preview}{nonotif}{protect}{mediaspoiler}{private}{noprivate}{admin}{user}{command}{allow_bot}{replytag}{repeat}` | ⚠️ (faqat welcome mention) |
| **Greetings:** `/welcome /setwelcome /resetwelcome /goodbye /setgoodbye /cleanwelcome` + noformat | ✅ welcome media (goodbye/cleanwelcome ❌) |
| **Echo:** `/echo /say /broadcast` (clone-only) | ❌ |

## Cleaning / Topics / Import-Export / Privacy / Advanced
| Rose | VectorGuard |
|---|---|
| **Clean commands:** `/cleancommand /keepcommand` (all/admin/user/other) | ❌ |
| **Clean bot msgs:** `/cleanmsg` (action/filter/note, clone-only) | ❌ |
| **Clean service:** `/cleanservice on/off/<type>` (join/leave/pin/photo/title/videochat) | ✅ (bizda oddiy toggle) |
| **Topics:** `/actiontopic /setactiontopic /newtopic /renametopic /closetopic /reopentopic /deletetopic` | ❌ |
| **Import/Export:** `/export [modules] /import [modules] /reset` (JSON, kategoriya-scoped) | ❌ |
| **Privacy:** `/privacy` (PM — data ko'rish/o'chirish, GDPR) | ❌ |
| **Bot-to-bot:** `/bot2bot off/admin/all /bot2botskipreview` + `{allow_bot}` | ❌ |
| **Silent actions:** `/silentactions on` (log channel kerak) + `{sban}{skick}` | ⚠️ |

---

## 🌊 KATTA TO'LQINLAR — implementatsiya rejasi (parity gap'lardan)

Rose docs'ga asosan, VectorGuard'ni Rose darajasiga olib chiqish uchun **to'lqinlar** (ROI + qiymat bo'yicha):

| To'lqin | Nima | Nega |
|---|---|---|
| **W1 — Mod tugatish** | d/s/t prefix oilasi (`/dban /sban /smute`...), `/promote /demote /adminlist`, `@admin` report tag, `/pin /permapin /unpin`, `/spurge /purgefrom/to`, warn config buyruqlar | Mod toolkit'ni Rose-teng qilish; @admin report — eng oson yuqori-qiymat |
| **W2 — Locks tizimi** | `/lock /unlock /locks /locktypes` + ~30 amaliy lock (url/forward/media/inline/button/emoji/rtl/cyrillic...) + custom action `{mode}` + allowlist | Rose'ning anti-spam yadrosi; bizda faqat link filtri |
| **W3 — Blocklist evolyutsiyasi** | glob (`* ** ? \`), matcherlar (`prefix: exact: lookalike: file: name: username: forward:`), mode (warn/ban/kick/mute/tban), per-item `{}` | Mavjud blacklist'ni Rose-darajaga; lookalike = spam oltini |
| **W4 — CAPTCHA & antiraid** | captcha mode tanlovi (bizda slider + button/math qo'shish), `/antiraid /autoantiraid`, antiflood config buyruqlar | Slider ustunligimiz + raid himoyasi |
| **W5 — Rich content** | fillings (~20 placeholder) notes/filters/welcome'da, `/filter` (+`{command}`), goodbye, note-link/private/repeat | Personalizatsiya; Rose'ning kundalik ishlatilishi |
| **W6 — Federations** | to'liq fed tizimi + **subscriptions** (anti-spambot fed) | Rose MOAT'i — network-effect |
| **W7 — Approval + Disable + Topics + Import/Export + Privacy** | `/approve`, `/disable`, topics, `/export/import`, `/privacy` | Admin UX to'liqligi |
| **W8 — Monetizatsiya** | white-label clone/instance + tier ($10/$50) via Stars — [[tgplatform-project]] | Rose'ning isbotlangan biznes-modeli |

**Eng yuqori ROI birinchi:** W1 (@admin report + prefixlar) → W2 (locks) → W3 (blocklist glob/lookalike) → W4 (captcha variety + antiraid).

---

*Tahlil to'liq tugadi: kanal (#1–424) + saytlar (missrose.org/believablebots.io) + to'liq docs. VectorGuard uchun implementatsiya checklist va 8 to'lqin tayyor. Qarorlar qabul qilishga tayyor.*
