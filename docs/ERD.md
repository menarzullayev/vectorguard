# VectorGuard — Data Model / ERD

> Manba: `src/vectorguard/shared/infrastructure/db/models.py` (runtime'да ishlatiladigan
> SQLAlchemy modellari). Migratsiyalar: `alembic/versions/` (head bilan mos). 2026-12-18.

26 ta jadval (+ `alembic_version`). **Muhim:** faqat `join_requests.group_id` да haqiqiy
`ForeignKey("groups.id")` bor. Boshqa barcha `group_id` / `fed_id` / `user_id` ustunlari —
oddiy `BigInteger` (indeksli, lekin **FK constraint YO'Q**). Ya'ni bog'lanishlar
*mantiqiy* (app darajasida), DB referensial yaxlitligi yo'q. ERD'да bu bog'lanishlar
ko'rsatilgan; `[app-FK]` — DB'да majburlanmagan degani.

---

## 1. Umumiy bog'lanish xaritasi (overview)

```mermaid
erDiagram
    GROUPS ||--o{ JOIN_REQUESTS : "has (real FK)"
    GROUPS ||--o{ WARNS : "app-FK"
    GROUPS ||--o{ LOCKS : "app-FK"
    GROUPS ||--o{ BLACKLIST_WORDS : "app-FK"
    GROUPS ||--o{ KEYWORD_FILTERS : "app-FK"
    GROUPS ||--o{ NOTES : "app-FK"
    GROUPS ||--o{ APPROVED_USERS : "app-FK"
    GROUPS ||--o{ ALLOWED_CHANNELS : "app-FK"
    GROUPS ||--o{ REPORT_ADMINS : "app-FK"
    GROUPS ||--o{ DISABLED_COMMANDS : "app-FK"
    GROUPS ||--o{ MOD_LOGS : "app-FK"
    GROUPS ||--o{ ANNOUNCEMENTS : "app-FK"
    GROUPS ||--o{ PAYMENTS : "app-FK"
    GROUPS ||--o{ SPAM_SAMPLES : "app-FK (nullable=global)"
    GROUPS ||--o| FED_CHATS : "chat_id (app-FK)"
    GROUPS ||--o| CONNECTIONS : "chat_id (app-FK)"

    FEDERATIONS ||--o{ FED_CHATS : "app-FK"
    FEDERATIONS ||--o{ FED_ADMINS : "app-FK"
    FEDERATIONS ||--o{ FED_BANS : "app-FK"
    FEDERATIONS ||--o{ FED_SUBS : "fed_id (app-FK)"
    FEDERATIONS ||--o{ FED_SUBS : "target_fed_id (self, app-FK)"

    USERS ||--o| CONNECTIONS : "user_id (app-FK)"
    USERS ||--o{ CLONE_BOTS : "owner_user_id (app-FK)"
    USERS ||--o{ PAYMENTS : "user_id (app-FK)"

    EMOJI_PACK_ITEMS }o--o{ EMOJI_SLOTS : "ROOT config (no FK)"
```

> `USERS` ko'p joyda (warns.user_id, join_requests.user_id, approved_users.user_id,
> fed_bans.user_id, user_activity.user_id ...) havola qilinadi, lekin `users` jadvali
> deyarli bo'sh (faqat til/premium saqlaydi) — shuning uchun bu chiziqlar overview'да
> chizilmagan (aks holda hamma narsa users'ga ulanib ketadi). Pastdagi domenlarда izohlangan.

---

## 2. Core & Access

`groups` — markaziy "hub" jadval (~48 ustun, bir nechta vazifani birlashtiradi).
To'liq ustunlar katalogi uchun 2.1 ga qarang.

```mermaid
erDiagram
    GROUPS {
        bigint id PK "Telegram chat_id"
        string title
        string tier "free|core|premium"
        bool bot_present
        bool is_active
        bigint owner_user_id "app-FK users"
        datetime created_at
    }
    USERS {
        bigint id PK "Telegram user_id"
        string language
        int premium_credit_days
        datetime created_at
    }
    CONNECTIONS {
        bigint user_id PK "DM → qaysi guruh"
        bigint chat_id "app-FK groups"
        string title
    }
    CLONE_BOTS {
        bigint bot_id PK "managed bot id"
        bigint owner_user_id "app-FK users"
        string username
        string token "enc: Fernet"
    }
    USERS ||--o| CONNECTIONS : "user_id"
    GROUPS ||--o| CONNECTIONS : "chat_id"
    USERS ||--o{ CLONE_BOTS : "owner_user_id"
```

### 2.1. `groups` ustunlari — vazifa bo'yicha guruhlangan (hammasi bitta jadval)

| Guruh (concern) | Ustunlar |
|---|---|
| Identifikatsiya | `id`(PK=chat_id), `title`, `created_at`, `bot_present`, `is_active`, `member_count`, `owner_user_id`, `language` |
| Greetings / Rules | `welcome_message`, `welcome_media_id`, `welcome_media_type`, `goodbye_text`, `clean_welcome`, `rules_text` |
| Captcha / Join | `captcha_mode`(slider\|button\|math), `open_captcha`, `verify_timeout_min` |
| Moderatsiya | `clean_service`, `filter_links`, `clean_commands`, `warn_limit`, `warn_action`, `warn_time_min`, `lock_action`, `blocklist_action` |
| Antiflood / Antiraid | `flood_max`, `flood_window`, `flood_mute`, `flood_action`, `antiraid_auto` |
| Anti-reklama (AI) | `antiad_enabled`, `antiad_action`, `antiad_threshold`, `antiad_grace_sec` |
| Admin xatti-harakati | `admin_error`, `anon_admin`, `verified_tag` |
| Log / Topic | `log_chat_id`, `log_bot_id`, `action_topic_id` |
| Monetizatsiya | `tier`, `tier_until`, `show_branding` |
| O'sish / Referral | `source_ref`, `referred_by`, `referral_rewarded` |
| Throttle / Eslatma | `setup_reminded_at`, `guard_alert_at` |

---

## 3. Join & Captcha

```mermaid
erDiagram
    GROUPS ||--o{ JOIN_REQUESTS : "group_id (REAL FK)"
    JOIN_REQUESTS {
        int id PK
        bigint group_id FK "→ groups.id"
        bigint bot_id "qaysi bot qabul qildi"
        bigint user_id
        string username
        string full_name
        string query_id UK "10s da o'ladi"
        string nonce UK "WebApp token"
        string source "query|dm|open"
        string status "pending|approved|declined|timeout|queued"
        string decline_reason "antiraid|fedban"
        int captcha_msg_id
        int slide_ms "anti-cheat"
        int challenge_answer "math, server-side"
        datetime opened_at
        datetime created_at
        datetime resolved_at
    }
```

---

## 4. Moderation (per-guruh)

```mermaid
erDiagram
    GROUPS ||--o{ WARNS : "group_id"
    GROUPS ||--o{ MOD_LOGS : "group_id"
    GROUPS ||--o{ LOCKS : "group_id"
    GROUPS ||--o{ BLACKLIST_WORDS : "group_id"
    GROUPS ||--o{ KEYWORD_FILTERS : "group_id"
    GROUPS ||--o{ NOTES : "group_id"
    GROUPS ||--o{ APPROVED_USERS : "group_id"
    GROUPS ||--o{ ALLOWED_CHANNELS : "group_id"
    GROUPS ||--o{ REPORT_ADMINS : "group_id"
    GROUPS ||--o{ DISABLED_COMMANDS : "group_id"

    WARNS {
        int id PK
        bigint group_id
        bigint user_id
        bigint admin_id
        string reason
        bool active
        datetime created_at
    }
    MOD_LOGS {
        int id PK
        bigint group_id
        bigint actor_id "0=avto"
        bigint target_id
        string action "ban|mute|kick|warn|purge|del..."
        string reason
        datetime created_at
    }
    LOCKS {
        int id PK
        bigint group_id
        string lock_type "32 tur; reason YO'Q"
    }
    BLACKLIST_WORDS {
        int id PK
        bigint group_id
        string word
        string match_mode "word|substring|glob|exact|lookalike|file|name|username"
        string action "None=Group.blocklist_action"
        string reason
    }
    KEYWORD_FILTERS {
        int id PK
        bigint group_id
        string keyword UK "uq(group_id,keyword)"
        string reply
        string match_mode
    }
    NOTES {
        int id PK
        bigint group_id
        string trigger
        string content
    }
    APPROVED_USERS {
        int id PK
        bigint group_id
        bigint user_id "uq(group_id,user_id)"
    }
    ALLOWED_CHANNELS {
        int id PK
        bigint group_id
        bigint chat_id "uq(group_id,chat_id)"
        string title
    }
    REPORT_ADMINS {
        int id PK
        bigint group_id
        bigint user_id "uq(group_id,user_id)"
    }
    DISABLED_COMMANDS {
        int id PK
        bigint group_id
        string command "uq(group_id,command)"
    }
```

---

## 5. Federation (W6)

```mermaid
erDiagram
    FEDERATIONS ||--o{ FED_CHATS : "fed_id"
    FEDERATIONS ||--o{ FED_ADMINS : "fed_id"
    FEDERATIONS ||--o{ FED_BANS : "fed_id"
    FEDERATIONS ||--o{ FED_SUBS : "fed_id (obuna bo'luvchi)"
    FEDERATIONS ||--o{ FED_SUBS : "target_fed_id (self-ref)"
    GROUPS ||--o| FED_CHATS : "chat_id = groups.id"

    FEDERATIONS {
        string id PK "uuid hex"
        string name
        bigint owner_user_id
        bigint log_chat_id
        datetime created_at
    }
    FED_CHATS {
        bigint chat_id PK "chat BITTA fedga tegishli"
        string fed_id
    }
    FED_ADMINS {
        int id PK
        string fed_id
        bigint user_id "uq(fed_id,user_id)"
    }
    FED_BANS {
        int id PK
        string fed_id
        bigint user_id "uq(fed_id,user_id)"
        string reason
        bigint banned_by
        datetime created_at
    }
    FED_SUBS {
        int id PK
        string fed_id "max 5, 1 daraja"
        string target_fed_id "uq(fed_id,target_fed_id)"
    }
```

---

## 6. Anti-reklama / Anti-spam (AI)

```mermaid
erDiagram
    GROUPS ||--o{ SPAM_SAMPLES : "group_id (nullable → global)"
    SPAM_SAMPLES {
        int id PK
        bigint group_id "None = global (ROOT)"
        string text
        bool is_spam
        bigint added_by
        datetime created_at
    }
```

> Guruh sozlamalari (`antiad_enabled/action/threshold/grace_sec`) `groups` ustunlarida
> (2.1 ga qarang). `spam_samples` — model o'quv namunalari.

---

## 7. Monetization & Growth

```mermaid
erDiagram
    GROUPS ||--o{ PAYMENTS : "group_id"
    USERS ||--o{ PAYMENTS : "user_id"
    GROUPS ||--o{ ANNOUNCEMENTS : "group_id"

    PAYMENTS {
        int id PK
        string charge_id UK "idempotent/refund"
        bigint user_id
        bigint group_id
        string tier
        int amount_stars
        bool refunded
        datetime created_at
    }
    ANNOUNCEMENTS {
        int id PK
        bigint group_id
        string text
        int interval_hours
        datetime next_run_at
        bool enabled
        bigint created_by
    }
    USER_ACTIVITY {
        date day PK
        bigint user_id PK
        string kind PK "join|webapp|verified|command|button|private|inline|setup|seen"
        bigint group_id PK "0 = shaxsiy"
    }
```

> `user_activity` — kompozit PK (`day,user_id,kind,group_id`). O'z DAU/WAU/MAU
> hisoblagichimiz; retention bilan tozalanadi (lifetime roster emas).

---

## 8. Emoji (ROOT config — guruhga bog'liq emas)

```mermaid
erDiagram
    EMOJI_PACK_ITEMS {
        int id PK
        string pack "uq(pack,emoji_id)"
        string emoji_id
        string base "fallback belgi"
    }
    EMOJI_SLOTS {
        string slot PK "shield|lock|star..."
        string emoji_id
        string fallback
    }
```

---

## 9. Legend / eslatmalar

- `PK` — primary key, `UK` — unique, `FK` — haqiqiy DB ForeignKey.
- `app-FK` — mantiqiy bog'lanish, DB'да **constraint yo'q** (oddiy indeksli ustun).
- `||--o{` — bir-ko'p, `||--o|` — bir- bitta(ixtiyoriy).
- Barcha `action`/`match_mode`/`status`/`tier` — `String(...)` (DB enum EMAS; qiymatlar app'да tekshiriladi).

---

## 10. Shubhali / dizayn nuqtalari (keyingi bosqich: birma-bir tuzatamiz)

| # | Nuqta | Tavsif / xavf |
|---|---|---|
| S1 | **FK constraint yo'q (join_requests'dan tashqari)** | ~25 jadval `group_id` ni oddiy `BigInteger` bilan bog'laydi. Guruh/fed o'chsa — `warns/locks/notes/blacklist/...` yetim qoladi (cascade yo'q). Referensial yaxlitlik DB'да majburlanmagan. |
| S2 | **`users` jadvali deyarli bo'sh** | `user_id` hamma joyda havola qilinadi, lekin `users`'да roster yo'q (faqat til/premium). FK qo'yib bo'lmaydi (user qatori mavjud bo'lmasligi mumkin). |
| S3 | **`groups` — God-table (~48 ustun)** | 10+ vazifa (moderatsiya, captcha, antiflood, antiad, monetizatsiya, o'sish, log) bitta jadvalда. Ko'p `None = global` semantikasi. |
| S4 | **`locks` — reason/action yo'q** | Faqat `group_id + lock_type`; per-lock sabab/amal yo'q (Rose pariteti uchun kerak). |
| S5 | **Yetim qatorlarни tozalash yo'q** | `bot_present=False` yoki guruh o'chganda bola qatorlar qoladi (faqat `mod_logs`/`user_activity` retention bor). Storage o'sadi. |
| S6 | **`tier` dublikati** | `groups.tier`/`tier_until` + `payments` alohida — drift xavfi (ikki manba). |
| S7 | **String-enumlar** | `action`, `match_mode`, `status`, `captcha_mode` — oddiy string; DB darajasida enum/CHECK yo'q (typo xavfi). |
| S8 | **Aralash sentinel qiymatlar** | `user_activity.group_id = 0` (shaxsiy), `spam_samples.group_id = NULL` (global) — har xil "global" belgisi. |
| S9 | **Rose pariteti bo'shliqlari** | `pins` moduli yo'q; `clean_service`/`clean_commands` global bool (per-tur emas); greetings granularligi (`kick_after`, `mute_for`, `mute_mode`) yo'q. |

Keyingi bosqichda bu nuqtalarni **birma-bir** muhokama qilib (har biriga variant + CTO tavsiya),
qadamma-qadam tuzatamiz. Bot API'ning eng so'nggi imkoniyatlari (managed bot, Mini App captcha,
member tag, widget dashboard) porting'да hisobga olinadi.
