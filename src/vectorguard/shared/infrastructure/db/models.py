from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy import false as sa_false
from sqlalchemy import true as sa_true
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # Telegram user_id
    # Qo'lda tanlangan til (None = Telegram language_code bo'yicha avtomatik)
    language: Mapped[str | None] = mapped_column(String(5), nullable=True)
    # Referal mukofoti: guruhi bo'lmagan referrer uchun saqlanadigan Premium kunlari.
    premium_credit_days: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# Column lengths of the Group text fields. PostgreSQL and MySQL reject longer values, so every write
# clips to these (dashboard, commands, panel); SQLite would accept more and hide the bug.
WELCOME_MESSAGE_MAX = 1000
RULES_TEXT_MAX = 2000


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # Telegram chat_id
    title: Mapped[str] = mapped_column(String(255))
    welcome_message: Mapped[str | None] = mapped_column(String(WELCOME_MESSAGE_MAX), nullable=True)
    # Welcome media (ixtiyoriy): Telegram file_id + turi (photo/video/animation)
    welcome_media_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    welcome_media_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Guruh qoidalari (/rules)
    rules_text: Mapped[str | None] = mapped_column(String(RULES_TEXT_MAX), nullable=True)
    # Xizmat xabarlarini (kirdi/chiqdi) avtomatik o'chirish
    clean_service: Mapped[bool] = mapped_column(Boolean, default=False)
    # Havola/forward filtri (admin bo'lmaganlarning link/forward xabarini o'chirish)
    filter_links: Mapped[bool] = mapped_column(Boolean, default=False)
    # Per-guruh warn sozlamalari (None = global settings'dan). W1.
    warn_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    warn_action: Mapped[str | None] = mapped_column(String(16), nullable=True)  # mute|ban|kick
    warn_time_min: Mapped[int | None] = mapped_column(Integer, nullable=True)  # action davomiyligi
    # Lock enforcement harakati (None = delete). delete|warn|mute|ban|kick. W2.
    lock_action: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Blocklist standart harakati (None = delete). W3. /blocklistmode.
    blocklist_action: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # W4. Captcha turi (None = math). slider|button|math. /captchamode.
    captcha_mode: Mapped[str | None] = mapped_column(String(12), nullable=True)
    # W4. Antiraid avtomatik aniqlash (ko'p qo'shilish → yangilarni rad et). /autoantiraid.
    antiraid_auto: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    # W4. Per-guruh antiflood (None = global settings). /setflood /setfloodmode /setfloodtimer.
    flood_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    flood_window: Mapped[int | None] = mapped_column(Integer, nullable=True)
    flood_mute: Mapped[int | None] = mapped_column(Integer, nullable=True)
    flood_action: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # W5. Xayrlashuv xabari (a'zo chiqqanda) + eski welcome'ni tozalash.
    goodbye_text: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    clean_welcome: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    # Welcome/goodbye yoqilganmi — matn saqlab, yuborishni to'xtatish (Rose should_*).
    welcome_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa_true())
    goodbye_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa_true())
    # W7. Forum topic — mod harakat/log xabarlari yuboriladigan topic (None = umumiy).
    action_topic_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Log kanal — mod harakatlar aks ettiriladi (None = o'chiq). log_bot_id = kanalda
    # admin bo'lgan bot (mirror shu bot orqali yuboriladi).
    log_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    log_bot_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # Clean commands — /buyruq xabarlarini qayta ishlangach avto-o'chirish (tozalik).
    clean_commands: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    # Per-tur tozalash maskasi (0 = hamma tur). clean_service/clean_commands yoqilganda qo'llanadi.
    clean_service_mask: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    clean_command_mask: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Pins (Rose 'pins'): antichannelpin — linked kanal auto-pin'ini bekor qilish;
    # cleanlinked — linked kanaldan avto-forward postlarni o'chirish.
    antichannelpin: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    cleanlinked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    # Admin modul. admin_error: non-admin buyruq ishlatganda xato javob (default ON).
    admin_error: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa_true())
    # anon_admin: anonim adminlarga (guruh nomidan yozuvchilar) ruxsat (default OFF — xavfsizlik).
    anon_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    # Anti-reklama. antiad_enabled: skaner yoqilganmi (default OFF — ixtiyoriy).
    # antiad_action: chegaradan oshganda nima qilish (None = warn).
    # antiad_threshold: 0..100 ball chegarasi (None = antiad.DEFAULT_THRESHOLD).
    # antiad_grace_sec: foydalanuvchiga o'zi o'chirishga beriladigan vaqt (0 = darhol).
    antiad_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    antiad_action: Mapped[str | None] = mapped_column(String(16), nullable=True)
    antiad_threshold: Mapped[int | None] = mapped_column(Integer, nullable=True)
    antiad_grace_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # B2. Tasdiqlangan a'zoga Member Tag (setChatMemberTag). None/bo'sh = o'chiq.
    verified_tag: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # W8. Monetizatsiya: tarif (free/core/premium) + amal qilish muddati (None = free/doimiy).
    tier: Mapped[str] = mapped_column(String(12), default="free", server_default="free")
    tier_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verify_timeout_min: Mapped[int] = mapped_column(Integer, default=5)
    # O'sish: qaysi kanal/havola orqali qo'shilgan (?startgroup=<ref>) va kim tavsiya qilgan.
    source_ref: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    referred_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    referral_rewarded: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa_false()
    )
    # "@bot himoyasida" yozuvi (Premium'da o'chirish mumkin).
    show_branding: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa_true())
    # Ochiq kirish (join request'siz) uchun guruh ichidagi captcha.
    open_captcha: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa_true())
    member_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Noto'g'ri sozlama haqida egaga oxirgi eslatma vaqti (throttle).
    setup_reminded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Owner'ga oxirgi "botni join so'rovlarni tekshiruvchi qilib tayinlang" xabari vaqti.
    guard_alert_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Botni guruhga qo'shgan admin — shaxsiy paneldagi guruhlar ro'yxati uchun
    owner_user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    # Guruh uchun majburiy til (None = foydalanuvchi language_code bo'yicha avtomatik)
    language: Mapped[str | None] = mapped_column(String(5), nullable=True)
    # Bot hozir guruhda admin/a'zomi (chiqarilsa False)
    bot_present: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    join_requests: Mapped[list[JoinRequest]] = relationship(back_populates="group")


class JoinRequest(Base):
    __tablename__ = "join_requests"
    __table_args__ = (Index("ix_join_requests_status_created", "status", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("groups.id"))
    # Qaysi bot bu so'rovni qabul qildi — approve ham shu bot orqali bo'lishi shart
    bot_id: Mapped[int] = mapped_column(BigInteger, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    full_name: Mapped[str] = mapped_column(String(255))
    # None = DM fallback (bot join so'rovlarni qayta ishlashga tayinlanmagan guruh).
    query_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    # query = guard-bot Mini App (Bot API 10.1), dm = user_chat_id orqali shaxsiy xabar.
    source: Mapped[str] = mapped_column(String(8), default="query", server_default="query")

    # Bir martalik token — WebApp URL'da beriladi, verify'da tekshiriladi.
    # query_id 10s da o'ladi, shuning uchun alohida uzoq-muddatli nonce.
    nonce: Mapped[str] = mapped_column(String(43), unique=True, index=True)

    # pending | approved | declined | timeout | queued (adminlar qo'lda hal qiladi)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    # declined uchun sabab: antiraid | fedban
    decline_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # source=open: guruh ichidagi captcha xabari (o'tgach/timeout'da o'chiriladi).
    captcha_msg_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Foydalanuvchi WebApp'ni ochgan vaqt — "ochmadi" va "ochib tashlab ketdi"ni ajratadi.
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Milliseconds user spent dragging — anti-cheat
    slide_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Server-авторитет challenge javobi (math rejimi). Serverда yaratiladi, verify'da
    # yuborilgan javob SHUNGA solishtiriladi — klient "to'g'ri" deb o'zi qaror qila olmaydi.
    challenge_answer: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    group: Mapped[Group] = relationship(back_populates="join_requests")


class Warn(Base):
    """Ogohlantirish — har biri alohida qator (audit + unwarn oxirgisini o'chiradi).

    Faol (active=True) warn'lar soni chegaradan oshsa → avtomatik jazo.
    """

    __tablename__ = "warns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(BigInteger, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    admin_id: Mapped[int] = mapped_column(BigInteger)  # warn bergan admin
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Federation(Base):
    """W6 — Federatsiya: ban ro'yxatini bo'lishuvchi chatlar guruhi. Egasi + adminlar."""

    __tablename__ = "federations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # uuid hex
    name: Mapped[str] = mapped_column(String(128))
    owner_user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    log_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FedChat(Base):
    """Chat aynan BITTA federatsiyaga tegishli (chat_id = PK)."""

    __tablename__ = "fed_chats"

    chat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    fed_id: Mapped[str] = mapped_column(String(36), index=True)


class FedAdmin(Base):
    """Federatsiyada fban qila oladigan foydalanuvchilar (egadan tashqari)."""

    __tablename__ = "fed_admins"
    __table_args__ = (UniqueConstraint("fed_id", "user_id", name="uq_fed_admins"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fed_id: Mapped[str] = mapped_column(String(36), index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)


class FedBan(Base):
    """Federatsiya bo'ylab ban qilingan foydalanuvchi."""

    __tablename__ = "fed_bans"
    __table_args__ = (UniqueConstraint("fed_id", "user_id", name="uq_fed_bans"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fed_id: Mapped[str] = mapped_column(String(36), index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    banned_by: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FedSub(Base):
    """Federatsiya boshqa fed banlariga obuna (max 5, bir daraja)."""

    __tablename__ = "fed_subs"
    __table_args__ = (UniqueConstraint("fed_id", "target_fed_id", name="uq_fed_subs"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fed_id: Mapped[str] = mapped_column(String(36), index=True)  # obuna bo'luvchi fed
    target_fed_id: Mapped[str] = mapped_column(String(36))  # obuna bo'linadigan fed


class ModLog(Base):
    """Moderatsiya harakatlari jurnali (DB — alohida kanal EMAS). /modlog ko'radi."""

    __tablename__ = "mod_logs"
    __table_args__ = (Index("ix_mod_logs_group_created", "group_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(BigInteger, index=True)
    actor_id: Mapped[int] = mapped_column(BigInteger)  # harakatni qilgan admin (0=avtomatik)
    target_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # ban|unban|mute|unmute|kick|warn|unwarn|purge|del|autowarn
    action: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class Note(Base):
    """#trigger → avtomatik javob (note/filter). /save /get /notes /clear."""

    __tablename__ = "notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(BigInteger, index=True)
    trigger: Mapped[str] = mapped_column(String(64))  # # siz, kichik harf
    content: Mapped[str] = mapped_column(String(2000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BlacklistWord(Base):
    """Blocklist elementi — mos xabar o'chiriladi + harakat. W3 bilan kengaytirildi.

    /addblocklist /unblocklist /blocklist /blocklistmode (+ eski /addblack aliaslar).
    """

    __tablename__ = "blacklist_words"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(BigInteger, index=True)
    word: Mapped[str] = mapped_column(String(128))  # pattern (kichik harf)
    # Moslik rejimi: word|substring|glob|prefix|exact|lookalike|file|name|username. W3.
    match_mode: Mapped[str] = mapped_column(String(16), default="word", server_default="word")
    # Per-item harakat (None = Group.blocklist_action). delete|warn|mute|ban|kick.
    action: Mapped[str | None] = mapped_column(String(16), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)


class SpamSample(Base):
    """Anti-reklama o'quv namunasi — adminlar /spam va /notspam bilan beradi.

    group_id = None → global namuna (barcha guruhlarga ta'sir qiladi; ROOT qo'shadi).
    Aks holda faqat o'sha guruh modeliga kiradi — har jamoaning "reklama" tushunchasi
    har xil (dev guruhda ish e'loni normal, o'quv guruhida yo'q).
    """

    __tablename__ = "spam_samples"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    text: Mapped[str] = mapped_column(String(1000))
    is_spam: Mapped[bool] = mapped_column(Boolean, index=True)
    added_by: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ApprovedUser(Base):
    """W7 — Ishonchli foydalanuvchi: kontent filtri/lock/blocklist'dan ozod. /approve /unapprove."""

    __tablename__ = "approved_users"
    __table_args__ = (UniqueConstraint("group_id", "user_id", name="uq_approved_users"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(BigInteger, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)


class AllowedChannel(Base):
    """Oq ro'yxatdagi kanal — postlari/forwardlari auto-moderatsiyadan (antiad/link/lock) OZOD.

    /allowchannel (kanal postiga reply yoki @username/id) qo'shadi; /disallowchannel olib
    tashlaydi. Kanal nomidan yozilgan yoki o'sha kanaldan forward qilingan xabar tekshirilmaydi.
    """

    __tablename__ = "allowed_channels"
    __table_args__ = (UniqueConstraint("group_id", "chat_id", name="uq_allowed_channels"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(BigInteger, index=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)  # oq ro'yxatdagi kanal id
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)


class ReportAdmin(Base):
    """@admin/@admins chaqirilganda notify oladigan adminlar ro'yxati. /addreport /delreport."""

    __tablename__ = "report_admins"
    __table_args__ = (UniqueConstraint("group_id", "user_id", name="uq_report_admins"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(BigInteger, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)


class DisabledCommand(Base):
    """W7 — Guruhda o'chirilgan buyruq (non-admin ishlatolmaydi). /disable /enable."""

    __tablename__ = "disabled_commands"
    __table_args__ = (UniqueConstraint("group_id", "command", name="uq_disabled_commands"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(BigInteger, index=True)
    command: Mapped[str] = mapped_column(String(32))


class KeywordFilter(Base):
    """W5 — kalit so'z → avtomatik javob (Rose 'filter'). /filter /stop /filters.

    Note (#trigger) dan farqi: xabar matnida kalit so'z uchrasa (# shart emas) javob beradi.
    """

    __tablename__ = "keyword_filters"
    __table_args__ = (UniqueConstraint("group_id", "keyword", name="uq_keyword_filters_grp_kw"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(BigInteger, index=True)
    keyword: Mapped[str] = mapped_column(String(128))  # kichik harf
    reply: Mapped[str] = mapped_column(String(2000))
    match_mode: Mapped[str] = mapped_column(String(16), default="word", server_default="word")


class EmojiPackItem(Base):
    """Custom emoji katalogi — addemoji packlaridan (tgmacicons/TgAndroidIcons/...).

    ROOT adminlar shu katalogdan slotlarga emoji tanlaydi (/emojifind). Seed: data/emoji_packs.json.
    """

    __tablename__ = "emoji_pack_items"
    __table_args__ = (UniqueConstraint("pack", "emoji_id", name="uq_emoji_pack_items"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pack: Mapped[str] = mapped_column(String(48), index=True)
    emoji_id: Mapped[str] = mapped_column(String(24), index=True)
    base: Mapped[str] = mapped_column(String(16))  # asosiy (fallback) emoji belgisi


class EmojiSlot(Base):
    """Loyiha emoji sloti → custom_emoji_id (ROOT admin sozlaydi). ce() shundan o'qiydi."""

    __tablename__ = "emoji_slots"

    slot: Mapped[str] = mapped_column(String(32), primary_key=True)  # shield, lock, star...
    emoji_id: Mapped[str] = mapped_column(String(24))
    fallback: Mapped[str] = mapped_column(String(16))


class Lock(Base):
    """Per-guruh qulf — lock_type mos xabarni non-admin yuborsa o'chiriladi. W2.

    /lock /unlock /locks /locktypes. Harakat Group.lock_action (delete=default).
    """

    __tablename__ = "locks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(BigInteger, index=True)
    lock_type: Mapped[str] = mapped_column(String(24))  # url|forward|media|sticker|...
    # Per-lock override (None = Group.lock_action) va sabab matni — Rose pariteti.
    action: Mapped[str | None] = mapped_column(String(16), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)


class Connection(Base):
    """Ulanish — foydalanuvchi DM'dan qaysi guruhni boshqaradi (/connect).

    Bir user → bitta ulangan guruh (user_id = PK). DM'da /connect <guruh> → o'sha
    guruh paneli ochiladi; ulanish keyingi safar uchun saqlanadi.
    """

    __tablename__ = "connections"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CloneBot(Base):
    """White-label klon — foydalanuvchi o'z boti (managed bot) VectorGuard kodini yuritadi.

    Bot API 9.6/10.0 managed bot: /clone → KeyboardButtonRequestManagedBot →
    managed_bot_created → getManagedBotToken → shu jadval + registry + webhook.
    """

    __tablename__ = "clone_bots"

    bot_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # managed bot user_id
    owner_user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Shifrlangan ("enc:"+Fernet ~180 belgi) yoki eski plaintext (migratsiyagacha).
    token: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Payment(Base):
    """Stars to'lov yozuvi (ledger) — idempotentlik (dedupe) va refund uchun.

    `charge_id` (telegram_payment_charge_id) UNIQUE: qayta yuborilgan successful_payment
    ikkinchi marta tarif bermaydi. refundStarPayment uchun ham shu charge_id kerak.
    """

    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    charge_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    group_id: Mapped[int] = mapped_column(BigInteger, index=True)
    tier: Mapped[str] = mapped_column(String(12))
    amount_stars: Mapped[int] = mapped_column(Integer)
    refunded: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Announcement(Base):
    """Jadvalli e'lon — guruhga belgilangan interval (soat) bilan takroriy yuboriladi."""

    __tablename__ = "announcements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(BigInteger, index=True)
    text: Mapped[str] = mapped_column(String(3000))
    interval_hours: Mapped[int] = mapped_column(Integer, default=24)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa_true())
    created_by: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserActivity(Base):
    """Kunlik faollik — o'z MAU/WAU/DAU hisoblagichimiz (Telegram MAU'ni API'da bermaydi).

    Bir foydalanuvchi bir kunda har tur (kind) va guruh bo'yicha bitta qator.
    kind: join|webapp|verified|command|button|private|inline|setup — bot bilan muloqot (MAU);
    seen — himoyalangan guruhda oddiy xabar (qamrov, MAU'ga kirmaydi). group_id 0 = shaxsiy.
    """

    __tablename__ = "user_activity"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kind: Mapped[str] = mapped_column(String(12), primary_key=True)
    group_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, default=0)
