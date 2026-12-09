from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Bir nechta bot — bir xil VectorGuard kodini ishlatadi.
    # BOT_TOKEN majburiy, BOT_TOKEN_2..BOT_TOKEN_5 ixtiyoriy.
    bot_token: str
    bot_token_2: str = ""
    bot_token_3: str = ""
    bot_token_4: str = ""
    bot_token_5: str = ""

    webhook_secret: str
    webapp_url: str
    verify_url: str

    # Webhook bazaviy URL (masalan https://bugvector.uz). Bo'sh bo'lsa webhook
    # o'rnatilmaydi — faqat verify+WebApp API ishlaydi (bot polling rejimida).
    webhook_base_url: str = ""

    database_url: str = "sqlite+aiosqlite:///./vectorguard.db"

    # Redis (rate-limit/cache uchun). Bo'sh bo'lsa in-memory ishlatiladi.
    # Masalan: redis://localhost:6379/0
    redis_url: str = ""
    # Monitoring (0007): Healthchecks check slug; key empty = no pings. Sentry: empty = off.
    hc_ping_key: str = ""
    hc_slug: str = "vectorguard-api"
    sentry_dsn: str = ""
    # Ops port (127.0.0.1): /health, /ready, /metrics. Empty = off.
    ops_port: str = ""

    # Rate-limit: bir user_id oynada nechta /verify urinishi
    rate_limit_max: int = 5
    rate_limit_window_sec: int = 60

    # Telegram API chidamliligi: retry (transient xatolar) + circuit breaker.
    tg_retry_max_attempts: int = 3  # transient xatoda qo'shimcha urinishlar soni
    tg_retry_base_delay: float = 0.3  # network/server backoff bazasi (0.3→0.6→1.2s)
    tg_retry_after_cap: float = 3.0  # RetryAfter shundan uzoq bo'lsa kutmaymiz (latency)
    cb_fail_threshold: int = 5  # ketma-ket transient xato → circuit ochiladi
    cb_reset_timeout: float = 30.0  # ochiq circuit cooldown (keyin half-open test)

    # Anti-flood: X xabar / Y soniya → avtomatik mute. Global (kill-switch bilan).
    flood_enabled: bool = True
    flood_max_messages: int = 12  # oynada shundan ko'p xabar → flood
    flood_window_sec: int = 6  # oyna (soniya)
    flood_mute_min: int = 30  # flood mute davomiyligi (daqiqa)
    flood_action: str = "mute"  # flood harakati: mute | ban | kick
    flood_notify: bool = True  # mute haqida guruhga qisqa xabar

    # Antiraid: qisqa oynada ko'p qo'shilish so'rovi → yangilarni avtomatik rad et.
    antiraid_threshold: int = 8  # oynada shundan ko'p join → raid
    antiraid_window_sec: int = 20  # aniqlash oynasi (soniya)
    antiraid_cooldown_min: int = 10  # raid aniqlangach yangilarni rad etish davomiyligi

    # Moderatsiya: warn (ogohlantirish) eskalatsiyasi.
    warn_limit: int = 3  # shuncha faol warn → avtomatik jazo
    warn_action: str = "mute"  # limitga yetganda: mute | ban | kick
    warn_action_min: int = 60  # mute/ban action davomiyligi (daqiqa, 0=doimiy)
    purge_max: int = 1000  # /purge bir marta o'chira oladigan maksimal oraliq

    # Analytics: haftalik digest (guruh egasiga avtomatik hisobot).
    digest_enabled: bool = True
    digest_interval_days: int = 7

    api_host: str = "0.0.0.0"
    api_port: int = 8000

    min_slide_ms: int = 400
    verify_timeout_min: int = 5
    # initData auth_date yangiligi (replay himoyasi). 0 = o'chiq. Telegram 24h ruxsat beradi;
    # biz qisqaroq (1 soat) — ushlangan initData abadiy qayta ishlatilmasligi uchun.
    init_data_max_age_sec: int = 3600

    # Logging level; the format is LOG_FORMAT (json default, console for local runs), see
    # core/logging.py.
    log_level: str = "INFO"

    # mod_logs saqlash muddati (kun). 0 = abadiy. Kuniga bir marta tozalanadi.
    modlog_retention_days: int = 365
    # user_activity (o'z MAU hisoblagichimiz) saqlash muddati (kun). 0 = abadiy.
    activity_retention_days: int = 400
    # Bot join so'rovlarga tayinlanmagan guruh egasiga ogohlantirish oralig'i (soat).
    guard_alert_hours: int = 24

    # Custom emoji (TgAndroidIcons pack) — faqat bot egasi Telegram Premium
    # bo'lsa ishlaydi (Bot API 9.4). False bo'lsa oddiy emoji fallback.
    use_custom_emoji: bool = True

    # W-onboarding: rasmiy news kanal (/start'da tugma). Bo'sh bo'lsa tugma ko'rinmaydi.
    news_channel_url: str = "https://t.me/BugVectorNews"

    # ROOT adminlar (emoji tizimini bot+bazadan sozlaydi). Vergul bilan ID'lar.
    root_admins_raw: str = "1808327630,1396503733"

    # Telegraph (telegra.ph) access_token — /policybuild siyosat sahifalarini yangilaydi.
    # Bo'sh bo'lsa /policy avval yaratilgan (data/policy_telegraph.json) URL'lardan foydalanadi.
    telegraph_token: str = ""

    # reason: computed_field not typed as a property in the stubs
    @computed_field  # type: ignore[prop-decorator]
    @property
    def bot_tokens(self) -> list[str]:
        """Sozlangan barcha tokenlar ro'yxati."""
        raw = [
            self.bot_token,
            self.bot_token_2,
            self.bot_token_3,
            self.bot_token_4,
            self.bot_token_5,
        ]
        return [t for t in raw if t.strip()]

    # reason: computed_field not typed as a property in the stubs
    @computed_field  # type: ignore[prop-decorator]
    @property
    def root_admins(self) -> set[int]:
        """ROOT admin user_id'lari to'plami (emoji sozlash huquqi)."""
        out: set[int] = set()
        for part in self.root_admins_raw.split(","):
            part = part.strip()
            if part.isdigit():
                out.add(int(part))
        return out

    # reason: computed_field not typed as a property in the stubs
    @computed_field  # type: ignore[prop-decorator]
    @property
    def token_by_bot_id(self) -> dict[int, str]:
        """bot_id → token. Token formati '<bot_id>:<hash>' dan ajratiladi."""
        result: dict[int, str] = {}
        for token in self.bot_tokens:
            bot_id = int(token.split(":", 1)[0])
            result[bot_id] = token
        return result


settings = Settings()
