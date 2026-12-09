"""Prometheus metrikalari — join/verify/slider/kick kuzatuvi.

/metrics endpoint orqali Prometheus scrape qiladi. Grafana'da grafik quriladi:
join count, approve rate, slider konversiya, o'rtacha slayder vaqti.
"""

from prometheus_client import Counter, Gauge, Histogram

# Join request'lar — result: pending | approved | declined | timeout
join_requests_total = Counter(
    "vectorguard_join_requests_total",
    "Guruhga kirish so'rovlari (natija bo'yicha)",
    ["result"],
)

# Join oqimi bosqichlari — stage: dm_sent | dm_failed | queued | opened | guard_alert
join_flow_total = Counter(
    "vectorguard_join_flow_total",
    "Join oqimi bosqichlari (DM fallback, queue, WebApp ochilishi)",
    ["stage"],
)

# Onboarding (A1) — stage: dm_sent | dm_failed | preset_applied
onboarding_total = Counter(
    "vectorguard_onboarding_total",
    "Bot qo'shilganda sozlash DM'i va preset tanlash",
    ["stage"],
)

# O'z MAU hisoblagichimiz (shared.application.activity) — window: 1d | 7d | 30d
active_users = Gauge(
    "vectorguard_active_users",
    "Bot bilan muloqot qilgan noyob foydalanuvchilar (oyna bo'yicha)",
    ["window"],
)
reach_users_30d = Gauge(
    "vectorguard_reach_users_30d",
    "30 kunda himoyalangan guruhlarda ko'ringan noyob foydalanuvchilar",
)

# Verify urinishlari — result: success | too_fast | invalid | rate_limited | not_found
verify_total = Counter(
    "vectorguard_verify_total",
    "Slayder verify urinishlari (natija bo'yicha)",
    ["result"],
)

# Slayder tortish vaqti (ms) — konversiya va anti-cheat tahlili
slide_ms = Histogram(
    "vectorguard_slide_ms",
    "Slayder tortish davomiyligi (ms)",
    buckets=[50, 100, 150, 300, 500, 1000, 2000, 5000],
)

# Timeout sweep kick'lari
kicks_total = Counter("vectorguard_kicks_total", "Timeout tufayli chiqarilganlar")

# Faol guruhlar (bot admin bo'lgan) — /health yangilaydi
active_groups = Gauge("vectorguard_active_groups", "Bot faol bo'lgan guruhlar soni")

# Telegram API chidamliligi
tg_retries_total = Counter(
    "vectorguard_tg_retries_total",
    "Telegram API transient xatoda qayta urinishlar (metod bo'yicha)",
    ["method"],
)
circuit_opens_total = Counter(
    "vectorguard_circuit_opens_total",
    "Circuit breaker ochilishlari (bot bo'yicha)",
    ["bot_id"],
)

# Anti-flood mute'lari
flood_mutes_total = Counter("vectorguard_flood_mutes_total", "Flood uchun mute qilinganlar")

# Moderatsiya harakatlari (ban/mute/kick/warn/...) — action bo'yicha
mod_actions_total = Counter(
    "vectorguard_mod_actions_total", "Moderatsiya harakatlari (tur bo'yicha)", ["action"]
)

# A'zolar dinamikasi — guruhdan chiqqanlar (join_requests_total{approved} kirishni beradi)
members_left_total = Counter("vectorguard_members_left_total", "Guruhdan chiqqan a'zolar")
