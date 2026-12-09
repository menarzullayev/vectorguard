"""Yengil, dependency'siz i18n. uz / ru / en.

Telegram `language_code` (masalan 'ru', 'en-US') → til kodi → matn.
Matnlardagi emoji'lar {placeholder} sifatida — t() ularni custom emoji (yoki
oddiy fallback) bilan to'ldiradi. Emoji nomlari: vectorguard.shared.emoji.CUSTOM_EMOJI.
"""

from __future__ import annotations

DEFAULT_LANG = "en"
SUPPORTED = ("uz", "ru", "en")

# Bot tomon (server) xabarlari. {wave},{stats},{check}... = emoji placeholder.
_MESSAGES: dict[str, dict[str, str]] = {
    "start": {
        "uz": (
            "{shield} <b>VectorGuard</b>\n\n"
            "Guruhingiz uchun ishonchli qo'riqchi.\n\n"
            "Har bir yangi a'zo bir necha soniyalik tekshiruvdan o'tadi — "
            "odamlar bemalol kiradi, botlar to'xtaydi.\n\n"
            "{lock} Xavfsiz    {bolt} Tez    {globe} 3 til"
        ),
        "ru": (
            "{shield} <b>VectorGuard</b>\n\n"
            "Надёжный страж вашей группы.\n\n"
            "Каждый новый участник проходит проверку за несколько секунд — "
            "люди входят свободно, боты останавливаются.\n\n"
            "{lock} Безопасно    {bolt} Быстро    {globe} 3 языка"
        ),
        "en": (
            "{shield} <b>VectorGuard</b>\n\n"
            "A reliable guardian for your group.\n\n"
            "Every new member passes a quick check in seconds — "
            "people get in freely, bots are stopped.\n\n"
            "{lock} Secure    {bolt} Fast    {globe} 3 languages"
        ),
    },
    "btn_add": {
        "uz": "Guruhni himoyalash",
        "ru": "Защитить группу",
        "en": "Protect group",
    },
    "btn_guide": {
        "uz": "Qanday ishlaydi",
        "ru": "Как это работает",
        "en": "How it works",
    },
    "btn_dashboard": {
        "uz": "Boshqaruv paneli",
        "ru": "Панель управления",
        "en": "Dashboard",
    },
    "guide": {
        "uz": (
            "{book} <b>O'rnatish qo'llanmasi</b>\n\n"
            "{one} <b>Guruhni himoyalash</b>\n"
            "«Guruhni himoyalash» tugmasini bosib, guruhingizni tanlang.\n\n"
            "{two} <b>«Process join requests» ni yoqing</b>\n"
            "Qo'shish oynasida (rasmga qarang) qizil tugmani yoqing — "
            "bu kirish so'rovlarini boshqarish uchun zarur. So'ng «Add Bot as Admin».\n\n"
            "{three} <b>Tasdiqlashni yoqing</b>\n"
            "Guruh → <i>Boshqarish → Havolalar → Kirishni tasdiqlash</i> "
            "(Approve New Members) ni yoqing.\n\n"
            "{check} Tayyor! Endi havola orqali kirgan har kim slayder tekshiruvidan o'tadi."
        ),
        "ru": (
            "{book} <b>Инструкция по установке</b>\n\n"
            "{one} <b>Защитить группу</b>\n"
            "Нажмите «Защитить группу» и выберите свою группу.\n\n"
            "{two} <b>Включите «Process join requests»</b>\n"
            "В окне добавления (см. фото) включите красный переключатель — "
            "он нужен для обработки заявок. Затем «Add Bot as Admin».\n\n"
            "{three} <b>Включите одобрение</b>\n"
            "Группа → <i>Управление → Ссылки → Одобрение вступления</i> "
            "(Approve New Members).\n\n"
            "{check} Готово! Теперь каждый, кто входит по ссылке, проходит проверку слайдером."
        ),
        "en": (
            "{book} <b>Setup guide</b>\n\n"
            "{one} <b>Protect group</b>\n"
            "Tap “Protect group” and choose your group.\n\n"
            "{two} <b>Enable “Process join requests”</b>\n"
            "In the Add Bot window (see photo) turn on the red toggle — "
            "it's required to handle join requests. Then “Add Bot as Admin”.\n\n"
            "{three} <b>Enable approval</b>\n"
            "Group → <i>Manage → Invite Links → Approve New Members</i>.\n\n"
            "{check} Done! Everyone who joins via the link now passes the slider check."
        ),
    },
    "stats_title": {
        "uz": "{stats} <b>{title} — statistika</b>",
        "ru": "{stats} <b>{title} — статистика</b>",
        "en": "{stats} <b>{title} — statistics</b>",
    },
    "stats_body": {
        "uz": (
            "Jami so'rovlar: <b>{total}</b>\n"
            "{check} Qabul qilindi: <b>{approved}</b>\n"
            "{cross} Rad etildi: <b>{declined}</b>\n"
            "{timer} Vaqt tugadi: <b>{timeout}</b>\n"
            "{hourglass} Kutilmoqda: <b>{pending}</b>"
        ),
        "ru": (
            "Всего запросов: <b>{total}</b>\n"
            "{check} Одобрено: <b>{approved}</b>\n"
            "{cross} Отклонено: <b>{declined}</b>\n"
            "{timer} Истекло время: <b>{timeout}</b>\n"
            "{hourglass} В ожидании: <b>{pending}</b>"
        ),
        "en": (
            "Total requests: <b>{total}</b>\n"
            "{check} Approved: <b>{approved}</b>\n"
            "{cross} Declined: <b>{declined}</b>\n"
            "{timer} Timed out: <b>{timeout}</b>\n"
            "{hourglass} Pending: <b>{pending}</b>"
        ),
    },
    "stats_ext_body": {
        "uz": (
            "Jami so'rovlar: <b>{total}</b>\n"
            "{check} Qabul: <b>{approved}</b> ({conversion}% konversiya)\n"
            "{cross} Rad: <b>{declined}</b>  {timer} Timeout: <b>{timeout}</b>\n"
            "{hourglass} Kutilmoqda: <b>{pending}</b>\n"
            "{robot} To'xtatilgan bot/spam: <b>{bots_stopped}</b>\n"
            "{timer} O'rtacha slider: <b>{avg_slide}</b> ms\n"
            "{chartup} 7 kunda kirgan: <b>{joins_7d}</b>\n"
            "{shield} Mod: ban <b>{bans}</b> · mute <b>{mutes}</b> · kick <b>{kicks}</b> · "
            "warn <b>{warns}</b>"
        ),
        "ru": (
            "Всего запросов: <b>{total}</b>\n"
            "{check} Принято: <b>{approved}</b> ({conversion}% конверсия)\n"
            "{cross} Отклонено: <b>{declined}</b>  {timer} Таймаут: <b>{timeout}</b>\n"
            "{hourglass} В ожидании: <b>{pending}</b>\n"
            "{robot} Остановлено ботов/спама: <b>{bots_stopped}</b>\n"
            "{timer} Средний слайдер: <b>{avg_slide}</b> мс\n"
            "{chartup} За 7 дней вошло: <b>{joins_7d}</b>\n"
            "{shield} Мод: бан <b>{bans}</b> · мут <b>{mutes}</b> · кик <b>{kicks}</b> · "
            "варн <b>{warns}</b>"
        ),
        "en": (
            "Total requests: <b>{total}</b>\n"
            "{check} Approved: <b>{approved}</b> ({conversion}% conversion)\n"
            "{cross} Declined: <b>{declined}</b>  {timer} Timeout: <b>{timeout}</b>\n"
            "{hourglass} Pending: <b>{pending}</b>\n"
            "{robot} Bots/spam stopped: <b>{bots_stopped}</b>\n"
            "{timer} Avg slider: <b>{avg_slide}</b> ms\n"
            "{chartup} Joined in 7 days: <b>{joins_7d}</b>\n"
            "{shield} Mod: ban <b>{bans}</b> · mute <b>{mutes}</b> · kick <b>{kicks}</b> · "
            "warn <b>{warns}</b>"
        ),
    },
    "digest_title": {
        "uz": "{stats} <b>{title} — haftalik hisobot</b>",
        "ru": "{stats} <b>{title} — недельный отчёт</b>",
        "en": "{stats} <b>{title} — weekly report</b>",
    },
    "only_group": {
        "uz": "{cross} Bu buyruq faqat guruhda ishlaydi.",
        "ru": "{cross} Эта команда работает только в группе.",
        "en": "{cross} This command works only in groups.",
    },
    "only_admin": {
        "uz": "{cross} Faqat adminlar bu buyruqni ishlata oladi.",
        "ru": "{cross} Только администраторы могут использовать эту команду.",
        "en": "{cross} Only admins can use this command.",
    },
    "setwelcome_usage": {
        "uz": "Foydalanish: /setwelcome &lt;xabar matni&gt;",
        "ru": "Использование: /setwelcome &lt;текст приветствия&gt;",
        "en": "Usage: /setwelcome &lt;welcome text&gt;",
    },
    "group_not_found": {
        "uz": "{cross} Guruh hali ro'yxatda yo'q. Kirish so'rovi kelgandan keyin urinib ko'ring.",
        "ru": "{cross} Группа ещё не в базе. Попробуйте после первого запроса на вступление.",
        "en": "{cross} Group not registered yet. Try again after the first join request.",
    },
    "welcome_saved": {
        "uz": "{check} Xush kelibsiz xabari saqlandi:\n\n{text}",
        "ru": "{check} Приветствие сохранено:\n\n{text}",
        "en": "{check} Welcome message saved:\n\n{text}",
    },
    # ── Admin panel (shaxsiy chat) ───────────────────────────────────────────
    "choose_group": {
        "uz": "{shield} Boshqariladigan guruhni tanlang:",
        "ru": "{shield} Выберите группу для управления:",
        "en": "{shield} Choose a group to manage:",
    },
    "no_groups": {
        "uz": (
            "{shield} Siz hali bot admin bo'lgan guruhga ega emassiz.\n\n"
            "Botni guruhingizga qo'shing — keyin bu yerda boshqarasiz."
        ),
        "ru": (
            "{shield} У вас пока нет групп, где бот администратор.\n\n"
            "Добавьте бота в группу — затем управляйте здесь."
        ),
        "en": (
            "{shield} You don't have any groups where the bot is an admin yet.\n\n"
            "Add the bot to your group — then manage it here."
        ),
    },
    "panel_title": {
        "uz": "{shield} <b>{title}</b>\nBoshqaruv paneli",
        "ru": "{shield} <b>{title}</b>\nПанель управления",
        "en": "{shield} <b>{title}</b>\nControl panel",
    },
    "btn_stats": {"uz": "Statistika", "ru": "Статистика", "en": "Statistics"},
    "btn_welcome": {"uz": "Welcome xabar", "ru": "Приветствие", "en": "Welcome message"},
    "btn_timeout": {"uz": "Timeout", "ru": "Timeout", "en": "Timeout"},
    "btn_lang": {"uz": "Til", "ru": "Язык", "en": "Language"},
    "btn_back": {"uz": "‹ Orqaga", "ru": "‹ Назад", "en": "‹ Back"},
    "btn_groups": {"uz": "‹ Guruhlar", "ru": "‹ Группы", "en": "‹ Groups"},
    # A2 presetlar + A1 avto-setup (feat/presets-autosetup)
    "btn_preset_soft": {"uz": "🟢 Yumshoq", "ru": "🟢 Мягкий", "en": "🟢 Soft"},
    "btn_preset_medium": {"uz": "🟡 O'rta", "ru": "🟡 Средний", "en": "🟡 Medium"},
    "btn_preset_strict": {"uz": "🔴 Qattiq", "ru": "🔴 Строгий", "en": "🔴 Strict"},
    "preset_name_soft": {"uz": "Yumshoq", "ru": "Мягкий", "en": "Soft"},
    "preset_name_medium": {"uz": "O'rta", "ru": "Средний", "en": "Medium"},
    "preset_name_strict": {"uz": "Qattiq", "ru": "Строгий", "en": "Strict"},
    "preset_applied": {
        "uz": "✅ {name} preset qo'llandi",
        "ru": "✅ Пресет «{name}» применён",
        "en": "✅ {name} preset applied",
    },
    "btn_open_panel": {"uz": "⚙️ To'liq panel", "ru": "⚙️ Полная панель", "en": "⚙️ Full panel"},
    "btn_live_widget": {"uz": "Jonli widget", "ru": "Живой виджет", "en": "Live widget"},
    "btn_member": {
        "uz": "👤 A'zo bo'yicha amal",
        "ru": "👤 Действие по участнику",
        "en": "👤 Member action",
    },
    "btn_announce": {"uz": "📢 E'lonlar", "ru": "📢 Объявления", "en": "📢 Announcements"},
    "btn_ann_add": {"uz": "➕ Yangi e'lon", "ru": "➕ Новое", "en": "➕ New"},
    "ann_list_title": {
        "uz": "{megaphone} <b>Jadvalli e'lonlar</b> ({n}/10)",
        "ru": "{megaphone} <b>Запланированные объявления</b> ({n}/10)",
        "en": "{megaphone} <b>Scheduled announcements</b> ({n}/10)",
    },
    "ann_empty": {
        "uz": "Hali e'lon yo'q. Yangi qo'shing.",
        "ru": "Пока пусто. Добавьте.",
        "en": "No announcements yet. Add one.",
    },
    "ann_add_text": {
        "uz": "{megaphone} E'lon matnini yuboring:",
        "ru": "{megaphone} Отправьте текст объявления:",
        "en": "{megaphone} Send the announcement text:",
    },
    "ann_add_interval": {
        "uz": "{timer} Necha soatda bir marta yuborilsin? (1–720) Raqam yuboring:",
        "ru": "{timer} Как часто (часы, 1–720)? Отправьте число:",
        "en": "{timer} How often (hours, 1–720)? Send a number:",
    },
    "ann_added": {
        "uz": "{check} E'lon qo'shildi (har {iv} soatda).",
        "ru": "{check} Добавлено (каждые {iv} ч.).",
        "en": "{check} Added (every {iv}h).",
    },
    "ann_limit": {
        "uz": "{cross} Limit (10 ta). Avval birini o'chiring.",
        "ru": "{cross} Лимит (10). Удалите одно.",
        "en": "{cross} Limit (10). Remove one first.",
    },
    "ann_bad_interval": {
        "uz": "Raqam 1–720 oralig'ida bo'lsin.",
        "ru": "Число 1–720.",
        "en": "Number must be 1–720.",
    },
    "member_pick_btn": {
        "uz": "👤 A'zoni tanlash",
        "ru": "👤 Выбрать участника",
        "en": "👤 Pick a member",
    },
    "member_pick_prompt": {
        "uz": "{group} Pastdagi tugma orqali a'zoni tanlang:",
        "ru": "{group} Выберите участника кнопкой ниже:",
        "en": "{group} Pick a member with the button below:",
    },
    "member_none": {
        "uz": "A'zo tanlanmadi.",
        "ru": "Участник не выбран.",
        "en": "No member selected.",
    },
    "ma_choose": {
        "uz": "{group} <b>{name}</b> (#{uid})\n\nAmalni tanlang:",
        "ru": "{group} <b>{name}</b> (#{uid})\n\nВыберите действие:",
        "en": "{group} <b>{name}</b> (#{uid})\n\nChoose an action:",
    },
    "btn_ma_tag": {"uz": "Teg", "ru": "Метка", "en": "Tag"},
    "btn_ma_ban": {"uz": "🚫 Ban", "ru": "🚫 Бан", "en": "🚫 Ban"},
    "btn_ma_unban": {"uz": "♻ Unban", "ru": "♻ Разбан", "en": "♻ Unban"},
    "ma_done_tag": {
        "uz": "{check} #{uid} teg bilan belgilandi.",
        "ru": "{check} #{uid} помечен.",
        "en": "{check} #{uid} tagged.",
    },
    "ma_done_ban": {
        "uz": "{shield} #{uid} ban qilindi.",
        "ru": "{shield} #{uid} забанен.",
        "en": "{shield} #{uid} banned.",
    },
    "ma_done_unban": {
        "uz": "{check} #{uid} banдан chiqarildi.",
        "ru": "{check} #{uid} разбанен.",
        "en": "{check} #{uid} unbanned.",
    },
    "ma_fail": {
        "uz": "{cross} Amal bajarilmadi (huquq?).",
        "ru": "{cross} Не удалось.",
        "en": "{cross} Action failed.",
    },
    "widget_sent": {
        "uz": "📊 Dashboard yuborildi",
        "ru": "📊 Панель отправлена",
        "en": "📊 Dashboard sent",
    },
    "widget_fail": {
        "uz": "Widget yuborilmadi (shaxsiy chatni oching).",
        "ru": "Не удалось (откройте личный чат).",
        "en": "Couldn't send (open the private chat).",
    },
    "btn_wizard": {
        "uz": "🧙 Sozlash sehrgari",
        "ru": "🧙 Мастер настройки",
        "en": "🧙 Setup wizard",
    },
    "wiz_step_lang": {
        "uz": "🧙 <b>Sozlash sehrgari</b>\n\nQadam 1/2 — guruh tilini tanlang:",
        "ru": "🧙 <b>Мастер настройки</b>\n\nШаг 1/2 — выберите язык группы:",
        "en": "🧙 <b>Setup wizard</b>\n\nStep 1/2 — choose the group language:",
    },
    "wiz_step_preset": {
        "uz": "🧙 Qadam 2/2 — himoya darajasini tanlang:\n\n{unlock} Yumshoq · {shield} O'rta · {lock} Qattiq",
        "ru": "🧙 Шаг 2/2 — выберите уровень защиты:",
        "en": "🧙 Step 2/2 — choose a protection level:",
    },
    "wiz_done": {
        "uz": "{check} <b>Tayyor!</b>\n\n{level} himoya o'rnatildi. Endi welcome qo'shing yoki to'liq panelni oching.",
        "ru": "{check} <b>Готово!</b>\n\nЗащита «{level}» установлена. Добавьте приветствие или откройте полную панель.",
        "en": "{check} <b>Done!</b>\n\n{level} protection is set. Add a welcome or open the full panel.",
    },
    "setup_dm_admin": {
        "uz": (
            "{shield} <b>{title}</b> himoyaga ulandi!\n\n"
            "Bir bosishda sozlang — yoki to'liq panelni oching.\n\n"
            "🟢 Yumshoq · 🟡 O'rta (tavsiya) · 🔴 Qattiq"
        ),
        "ru": (
            "{shield} <b>{title}</b> под защитой!\n\n"
            "Настройте одним нажатием — или откройте полную панель.\n\n"
            "🟢 Мягкий · 🟡 Средний (рек.) · 🔴 Строгий"
        ),
        "en": (
            "{shield} <b>{title}</b> is now protected!\n\n"
            "Set it up in one tap — or open the full panel.\n\n"
            "🟢 Soft · 🟡 Medium (rec.) · 🔴 Strict"
        ),
    },
    "setup_dm_member": {
        "uz": (
            "{shield} Meni <b>{title}</b> guruhiga qo'shdingiz.\n\n"
            "To'liq ishlashim uchun meni <b>admin</b> qiling (xabar o'chirish va "
            "cheklash huquqlari bilan). Keyin bu yerda sozlaymiz."
        ),
        "ru": (
            "{shield} Вы добавили меня в группу <b>{title}</b>.\n\n"
            "Чтобы я работал полноценно, сделайте меня <b>администратором</b> "
            "(с правами удалять и ограничивать). Затем настроим здесь."
        ),
        "en": (
            "{shield} You added me to <b>{title}</b>.\n\n"
            "To work fully, please make me an <b>admin</b> (with delete and "
            "restrict rights). Then we'll set it up here."
        ),
    },
    "setup_group_hint": {
        "uz": "{shield} Rahmat! Meni sozlash uchun shaxsiy yozing: /start",
        "ru": "{shield} Спасибо! Напишите мне в личные для настройки: /start",
        "en": "{shield} Thanks! Message me privately to set up: /start",
    },
    "welcome_prompt": {
        "uz": "{wave} Welcome yuboring — matn yoki media (rasm/video/GIF).\n\nJoriy: {current}",
        "ru": "{wave} Отправьте приветствие — текст или медиа (фото/видео).\n\nТекущее: {current}",
        "en": "{wave} Send a welcome — text or media (photo/video/GIF).\n\nCurrent: {current}",
    },
    "welcome_none": {
        "uz": "<i>o'rnatilmagan</i>",
        "ru": "<i>не задано</i>",
        "en": "<i>not set</i>",
    },
    "btn_welcome_clear": {"uz": "O'chirish", "ru": "Удалить", "en": "Clear"},
    "btn_vtag": {"uz": "Tasdiq tegi", "ru": "Метка", "en": "Verified tag"},
    "vtag_none": {"uz": "o'rnatilmagan", "ru": "не задана", "en": "not set"},
    "vtag_prompt": {
        "uz": "{tag} Tasdiqlangan a'zolar uchun teg yuboring (≤16 belgi, emoji yo'q).\n\nJoriy: {current}\n\nMisol: Tasdiqlangan",
        "ru": "{tag} Отправьте метку для проверенных (≤16 симв., без emoji).\n\nТекущая: {current}\n\nПример: Проверен",
        "en": "{tag} Send a tag for verified members (≤16 chars, no emoji).\n\nCurrent: {current}\n\nExample: Verified",
    },
    "vtag_saved": {
        "uz": "{tag} Teg o'rnatildi: <b>{name}</b>\n\nTekshiruvdan o'tgan yangi a'zolar shu teg bilan belgilanadi.",
        "ru": "{tag} Метка задана: <b>{name}</b>\n\nПрошедшие проверку новые участники получат эту метку.",
        "en": "{tag} Tag set: <b>{name}</b>\n\nVerified new members will be tagged with it.",
    },
    "vtag_invalid": {
        "uz": "Teg bo'sh yoki yaroqsiz (faqat emoji?). Qayta yuboring.",
        "ru": "Метка пустая или неверная. Отправьте снова.",
        "en": "Tag is empty or invalid (emoji only?). Send again.",
    },
    "vtag_cleared": {
        "uz": "{tag} Teg o'chirildi.",
        "ru": "{tag} Метка удалена.",
        "en": "{tag} Tag cleared.",
    },
    "btn_welcome_preview": {"uz": "Ko'rish", "ru": "Просмотр", "en": "Preview"},
    "welcome_preview_none": {
        "uz": "Welcome hali o'rnatilmagan.",
        "ru": "Приветствие ещё не задано.",
        "en": "Welcome is not set yet.",
    },
    "welcome_preview_header": {
        "uz": "{eye} <b>Welcome ko'rinishi</b> (yangi a'zo shuni ko'radi):",
        "ru": "{eye} <b>Так выглядит приветствие</b> (его увидит новый участник):",
        "en": "{eye} <b>Welcome preview</b> (new members will see this):",
    },
    "welcome_preview_fail": {
        "uz": "Ko'rsatib bo'lmadi.",
        "ru": "Не удалось показать.",
        "en": "Couldn't show preview.",
    },
    "welcome_cleared": {
        "uz": "{check} Welcome xabar o'chirildi.",
        "ru": "{check} Приветствие удалено.",
        "en": "{check} Welcome message cleared.",
    },
    "welcome_media_saved": {
        "uz": "{check} Media welcome saqlandi.",
        "ru": "{check} Медиа-приветствие сохранено.",
        "en": "{check} Media welcome saved.",
    },
    # ── Rules (/rules, panel) ────────────────────────────────────────────────
    "btn_rules": {"uz": "Qoidalar", "ru": "Правила", "en": "Rules"},
    "btn_rules_clear": {"uz": "O'chirish", "ru": "Удалить", "en": "Clear"},
    "rules_none": {"uz": "<i>o'rnatilmagan</i>", "ru": "<i>не заданы</i>", "en": "<i>not set</i>"},
    "rules_prompt": {
        "uz": "{book} Guruh qoidalari matnini yuboring.\n\nJoriy: {current}",
        "ru": "{book} Отправьте текст правил группы.\n\nТекущие: {current}",
        "en": "{book} Send the group rules text.\n\nCurrent: {current}",
    },
    "rules_saved": {
        "uz": "{check} Qoidalar saqlandi.",
        "ru": "{check} Правила сохранены.",
        "en": "{check} Rules saved.",
    },
    "rules_cleared": {
        "uz": "{check} Qoidalar o'chirildi.",
        "ru": "{check} Правила удалены.",
        "en": "{check} Rules cleared.",
    },
    "rules_show": {
        "uz": "{book} <b>Guruh qoidalari</b>\n\n{rules}",
        "ru": "{book} <b>Правила группы</b>\n\n{rules}",
        "en": "{book} <b>Group rules</b>\n\n{rules}",
    },
    "rules_not_set": {
        "uz": "{book} Bu guruhda qoidalar hali o'rnatilmagan.",
        "ru": "{book} В этой группе правила ещё не заданы.",
        "en": "{book} No rules set for this group yet.",
    },
    "setrules_usage": {
        "uz": "Foydalanish: /setrules &lt;qoidalar matni&gt;",
        "ru": "Использование: /setrules &lt;текст правил&gt;",
        "en": "Usage: /setrules &lt;rules text&gt;",
    },
    # ── Anti-flood ───────────────────────────────────────────────────────────
    "flood_muted": {
        "uz": "{cross} {user} flud uchun {min} daqiqaga vaqtincha ovozsiz qilindi.",
        "ru": "{cross} {user} временно заглушён на {min} мин за флуд.",
        "en": "{cross} {user} was muted for {min} min for flooding.",
    },
    # ── Moderatsiya (ban/mute/kick/warn + tozalash) ──────────────────────────
    "mod_no_target": {
        "uz": "{cross} Nishonni ko'rsating: xabarga reply qiling yoki @username/ID bering.",
        "ru": "{cross} Укажите цель: ответьте на сообщение или дайте @username/ID.",
        "en": "{cross} Specify a target: reply to a message or give @username/ID.",
    },
    "mod_cant_admin": {
        "uz": "{cross} Adminga nisbatan bu amalni bajarib bo'lmaydi.",
        "ru": "{cross} Это действие нельзя применить к администратору.",
        "en": "{cross} Can't apply this action to an admin.",
    },
    "mod_failed": {
        "uz": "{cross} Amal bajarilmadi (huquq yetarli emas yoki xatolik).",
        "ru": "{cross} Не удалось выполнить (нет прав или ошибка).",
        "en": "{cross} Action failed (missing rights or an error).",
    },
    "mod_reply_needed": {
        "uz": "{cross} Bu buyruq uchun xabarga reply qiling.",
        "ru": "{cross} Для этой команды ответьте на сообщение.",
        "en": "{cross} Reply to a message to use this command.",
    },
    "mod_tusage": {
        "uz": "Foydalanish: /tban 2h [sabab] (reply) yoki /tban @user 2h. Muddat: 30m/2h/1d.",
        "ru": "Использование: /tban 2h [причина] (reply) или /tban @user 2h. Срок: 30m/2h/1d.",
        "en": "Usage: /tban 2h [reason] (reply) or /tban @user 2h. Duration: 30m/2h/1d.",
    },
    "reactions_deleted": {
        "uz": "{check} {user}ning reaksiyasi ushbu xabardan olib tashlandi.",
        "ru": "{check} Реакция {user} удалена с этого сообщения.",
        "en": "{check} {user}'s reaction was removed from this message.",
    },
    "reactions_purged": {
        "uz": "{check} {user}ning guruhdagi barcha reaksiyalari tozalandi.",
        "ru": "{check} Все реакции {user} в этой группе удалены.",
        "en": "{check} All of {user}'s reactions in this group were cleared.",
    },
    "setlog_usage": {
        "uz": "{cross} Kanaldan xabarni bu yerga forward qilib /setlog deb reply qiling, "
        "yoki /setlog @kanal (bot kanalda admin bo'lishi shart).",
        "ru": "{cross} Перешлите сообщение из канала и ответьте /setlog, или /setlog @канал "
        "(бот должен быть админом канала).",
        "en": "{cross} Forward a message from the channel and reply /setlog, or /setlog "
        "@channel (the bot must be admin there).",
    },
    "setlog_failed": {
        "uz": "{cross} Kanalga yoza olmadim — bot o'sha kanalda admin ekanini tekshiring.",
        "ru": "{cross} Не удалось написать в канал — убедитесь, что бот там админ.",
        "en": "{cross} Couldn't post to the channel — make sure the bot is admin there.",
    },
    "setlog_connected": {
        "uz": "{check} VectorGuard log kanali ulandi. Mod harakatlar shu yerda ko'rinadi.",
        "ru": "{check} Лог-канал VectorGuard подключён. Действия модерации будут здесь.",
        "en": "{check} VectorGuard log channel connected. Moderation actions will appear here.",
    },
    "setlog_done": {
        "uz": "{check} Log kanal o'rnatildi — mod harakatlar unga aks ettiriladi.",
        "ru": "{check} Лог-канал установлен — действия модерации будут дублироваться туда.",
        "en": "{check} Log channel set — moderation actions will be mirrored there.",
    },
    "unsetlog_done": {
        "uz": "{check} Log kanal o'chirildi.",
        "ru": "{check} Лог-канал отключён.",
        "en": "{check} Log channel disabled.",
    },
    "logchannel_on": {
        "uz": "{clipboard} Log kanal yoqilgan: <code>{chat}</code>",
        "ru": "{clipboard} Лог-канал включён: <code>{chat}</code>",
        "en": "{clipboard} Log channel is on: <code>{chat}</code>",
    },
    "logchannel_off": {
        "uz": "{clipboard} Log kanal o'rnatilmagan. /setlog bilan yoqing.",
        "ru": "{clipboard} Лог-канал не установлен. Включите через /setlog.",
        "en": "{clipboard} No log channel set. Enable it with /setlog.",
    },
    "cleancommands_on": {
        "uz": "{check} Clean commands YOQILDI — buyruq xabarlari avto-o'chiriladi.",
        "ru": "{check} Clean commands ВКЛючены — командные сообщения будут удаляться.",
        "en": "{check} Clean commands ON — command messages will be auto-deleted.",
    },
    "cleancommands_off": {
        "uz": "{check} Clean commands o'chirildi.",
        "ru": "{check} Clean commands выключены.",
        "en": "{check} Clean commands OFF.",
    },
    "admincache_done": {
        "uz": "{check} Admin keshi yangilandi — yangi adminlar darhol tan olinadi.",
        "ru": "{check} Кэш админов обновлён — новые админы учтены сразу.",
        "en": "{check} Admin cache refreshed — new admins recognized immediately.",
    },
    "adminerror_on": {
        "uz": "{check} Admin-xato xabarlari YOQILDI — oddiy foydalanuvchi admin buyrug'ini "
        "ishlatsa ogohlantiriladi.",
        "ru": "{check} Сообщения об ошибке ВКЛючены — обычные пользователи получат "
        "предупреждение при попытке админ-команды.",
        "en": "{check} Admin-error messages ON — normal users are warned when using "
        "admin commands.",
    },
    "adminerror_off": {
        "uz": "{check} Admin-xato xabarlari o'chirildi — admin buyruqlari oddiy "
        "foydalanuvchilar uchun jimgina e'tiborsiz qoldiriladi.",
        "ru": "{check} Сообщения об ошибке выключены — админ-команды обычных "
        "пользователей молча игнорируются.",
        "en": "{check} Admin-error messages OFF — admin commands from normal users "
        "are silently ignored.",
    },
    "anonadmin_on": {
        "uz": "{warning} Anonim adminlarga ruxsat YOQILDI — guruh nomidan yozuvchilar "
        "huquq tekshiruvisiz admin buyruqlarini ishlata oladi. Tavsiya etilmaydi.",
        "ru": "{warning} Анонимные админы ВКЛючены — пишущие от имени группы могут "
        "использовать админ-команды без проверки прав. Не рекомендуется.",
        "en": "{warning} Anonymous admins ON — those posting as the group can use "
        "admin commands without permission checks. Not recommended.",
    },
    "anonadmin_off": {
        "uz": "{check} Anonim adminlarga ruxsat o'chirildi (standart) — anonim rejimni "
        "o'chirib buyruq ishlating.",
        "ru": "{check} Анонимные админы выключены (по умолчанию) — отключите анонимный "
        "режим, чтобы использовать команды.",
        "en": "{check} Anonymous admins OFF (default) — turn off anonymous mode to use commands.",
    },
    "anon_blocked": {
        "uz": "{cross} Anonim adminlar buyruq ishlata olmaydi. Anonim rejimni o'chiring "
        "yoki admin /anonadmin on bilan ruxsat bersin.",
        "ru": "{cross} Анонимные админы не могут использовать команды. Отключите анонимный "
        "режим или включите /anonadmin on.",
        "en": "{cross} Anonymous admins can't use commands. Disable anonymous mode or "
        "have an admin enable it with /anonadmin on.",
    },
    "mod_already_admin": {
        "uz": "{cross} {user} allaqachon admin.",
        "ru": "{cross} {user} уже админ.",
        "en": "{cross} {user} is already an admin.",
    },
    "mod_not_admin": {
        "uz": "{cross} {user} admin emas.",
        "ru": "{cross} {user} не админ.",
        "en": "{cross} {user} is not an admin.",
    },
    "mod_cant_demote_self": {
        "uz": "{cross} O'zingizni demote qila olmaysiz.",
        "ru": "{cross} Нельзя снять админку с себя.",
        "en": "{cross} You can't demote yourself.",
    },
    "mod_cant_demote_owner": {
        "uz": "{cross} Guruh egasini demote qilib bo'lmaydi.",
        "ru": "{cross} Нельзя снять админку с владельца группы.",
        "en": "{cross} You can't demote the group owner.",
    },
    "mod_promoted_titled": {
        "uz": "{check} {user} admin bo'ldi — «{title}».",
        "ru": "{check} {user} назначен админом — «{title}».",
        "en": "{check} {user} promoted to admin — “{title}”.",
    },
    "mod_promoted_notitle": {
        "uz": "{check} {user} admin bo'ldi, lekin lavozim nomini o'rnatib bo'lmadi "
        "(bot huquqi yetmasligi mumkin).",
        "ru": "{check} {user} назначен админом, но титул задать не удалось "
        "(возможно, у бота нет прав).",
        "en": "{check} {user} promoted to admin, but the custom title couldn't be set "
        "(the bot may lack permission).",
    },
    "btn_adminerror_on": {
        "uz": "Admin-xato: ✅ Yoniq",
        "ru": "Ошибка-админ: ✅ Вкл",
        "en": "Admin error: ✅ ON",
    },
    "btn_adminerror_off": {
        "uz": "Admin-xato: ⚪ O'chiq",
        "ru": "Ошибка-админ: ⚪ Выкл",
        "en": "Admin error: ⚪ OFF",
    },
    "btn_anonadmin_on": {
        "uz": "Anonim admin: ✅ Yoniq",
        "ru": "Аноним-админ: ✅ Вкл",
        "en": "Anon admin: ✅ ON",
    },
    "btn_anonadmin_off": {
        "uz": "Anonim admin: ⚪ O'chiq",
        "ru": "Аноним-админ: ⚪ Выкл",
        "en": "Anon admin: ⚪ OFF",
    },
    "mod_banned": {
        "uz": "{check} {user} ban qilindi.",
        "ru": "{check} {user} забанен.",
        "en": "{check} {user} banned.",
    },
    "mod_unbanned": {
        "uz": "{check} {user} banidan chiqarildi.",
        "ru": "{check} {user} разбанен.",
        "en": "{check} {user} unbanned.",
    },
    "mod_muted": {
        "uz": "{check} {user} ovozsiz qilindi.",
        "ru": "{check} {user} заглушён.",
        "en": "{check} {user} muted.",
    },
    "mod_unmuted": {
        "uz": "{check} {user} ovozi tiklandi.",
        "ru": "{check} {user} размучен.",
        "en": "{check} {user} unmuted.",
    },
    "mod_kicked": {
        "uz": "{check} {user} chiqarildi.",
        "ru": "{check} {user} исключён.",
        "en": "{check} {user} kicked.",
    },
    "mod_tbanned": {
        "uz": "{check} {user} {dur}ga ban qilindi.",
        "ru": "{check} {user} забанен на {dur}.",
        "en": "{check} {user} banned for {dur}.",
    },
    "mod_tmuted": {
        "uz": "{check} {user} {dur}ga ovozsiz qilindi.",
        "ru": "{check} {user} заглушён на {dur}.",
        "en": "{check} {user} muted for {dur}.",
    },
    "mod_warned": {
        "uz": "{cross} {user} ogohlantirildi ({n}/{limit}).",
        "ru": "{cross} {user} предупреждён ({n}/{limit}).",
        "en": "{cross} {user} warned ({n}/{limit}).",
    },
    "mod_warn_limit": {
        "uz": "{cross} {user} {limit} ta ogohlantirishga yetdi → {action}.",
        "ru": "{cross} {user} набрал {limit} предупреждений → {action}.",
        "en": "{cross} {user} reached {limit} warnings → {action}.",
    },
    "mod_unwarned": {
        "uz": "{check} {user} ogohlantirishi olib tashlandi ({n} qoldi).",
        "ru": "{check} Предупреждение {user} снято (осталось {n}).",
        "en": "{check} Warning removed for {user} ({n} left).",
    },
    "mod_no_warns": {
        "uz": "{check} {user}da faol ogohlantirish yo'q.",
        "ru": "{check} У {user} нет активных предупреждений.",
        "en": "{check} {user} has no active warnings.",
    },
    "mod_purged": {
        "uz": "{check} {n} tagacha xabar o'chirildi.",
        "ru": "{check} Удалено до {n} сообщений.",
        "en": "{check} Purged up to {n} messages.",
    },
    "mod_purge_too_big": {
        "uz": "{cross} Juda ko'p — bir marta {n} tadan ortiq emas. Yaqinroq xabarga reply qiling.",
        "ru": "{cross} Слишком много — не более {n} за раз. Ответьте на более близкое сообщение.",
        "en": "{cross} Too many — max {n} at once. Reply to a closer message.",
    },
    "mod_log_title": {
        "uz": "{book} <b>So'nggi moderatsiya harakatlari</b>",
        "ru": "{book} <b>Последние действия модерации</b>",
        "en": "{book} <b>Recent moderation actions</b>",
    },
    "mod_log_empty": {
        "uz": "{book} Hali moderatsiya harakatlari yo'q.",
        "ru": "{book} Пока нет действий модерации.",
        "en": "{book} No moderation actions yet.",
    },
    "btn_clean_on": {
        "uz": "Service tozalash: ✅ Yoniq",
        "ru": "Чистка служебных: ✅ Вкл",
        "en": "Clean service: ✅ ON",
    },
    "btn_clean_off": {
        "uz": "Service tozalash: ⚪ O'chiq",
        "ru": "Чистка служебных: ⚪ Выкл",
        "en": "Clean service: ⚪ OFF",
    },
    "clean_toggled": {
        "uz": "{check} Xizmat xabarlarini tozalash: {state}.",
        "ru": "{check} Чистка служебных сообщений: {state}.",
        "en": "{check} Service message cleanup: {state}.",
    },
    # ── Filtrlar (note/#trigger + blacklist + link) ──────────────────────────
    "note_save_usage": {
        "uz": "Foydalanish: /save &lt;trigger&gt; &lt;matn&gt;. So'ng #trigger javob beradi.",
        "ru": "Использование: /save &lt;триггер&gt; &lt;текст&gt;. Потом #триггер выдаёт ответ.",
        "en": "Usage: /save &lt;trigger&gt; &lt;reply text&gt;. Then #trigger returns the reply.",
    },
    "note_get_usage": {
        "uz": "Foydalanish: /get &lt;trigger&gt;",
        "ru": "Использование: /get &lt;триггер&gt;",
        "en": "Usage: /get &lt;trigger&gt;",
    },
    "note_saved": {
        "uz": "{check} Note saqlandi: #{trigger}",
        "ru": "{check} Заметка сохранена: #{trigger}",
        "en": "{check} Note saved: #{trigger}",
    },
    "note_cleared": {
        "uz": "{check} Note o'chirildi: #{trigger}",
        "ru": "{check} Заметка удалена: #{trigger}",
        "en": "{check} Note cleared: #{trigger}",
    },
    "note_none": {
        "uz": "{cross} Bunday note yo'q.",
        "ru": "{cross} Такой заметки нет.",
        "en": "{cross} No such note.",
    },
    "notes_empty": {
        "uz": "{book} Bu guruhda note yo'q.",
        "ru": "{book} В этой группе нет заметок.",
        "en": "{book} No notes in this group.",
    },
    "notes_list": {
        "uz": "{book} <b>Notelar:</b>\n{notes}",
        "ru": "{book} <b>Заметки:</b>\n{notes}",
        "en": "{book} <b>Notes:</b>\n{notes}",
    },
    "black_usage": {
        "uz": "Foydalanish: /addblack &lt;so'z&gt; (yoki /unblack &lt;so'z&gt;)",
        "ru": "Использование: /addblack &lt;слово&gt; (или /unblack &lt;слово&gt;)",
        "en": "Usage: /addblack &lt;word&gt; (or /unblack &lt;word&gt;)",
    },
    "black_added": {
        "uz": "{check} Blacklistga qo'shildi: {word}",
        "ru": "{check} Добавлено в чёрный список: {word}",
        "en": "{check} Added to blacklist: {word}",
    },
    "black_removed": {
        "uz": "{check} Blacklistdan olib tashlandi: {word}",
        "ru": "{check} Удалено из чёрного списка: {word}",
        "en": "{check} Removed from blacklist: {word}",
    },
    "black_empty": {
        "uz": "{book} Blacklist bo'sh.",
        "ru": "{book} Чёрный список пуст.",
        "en": "{book} Blacklist is empty.",
    },
    "black_list": {
        "uz": "{book} <b>Blacklist:</b>\n{words}",
        "ru": "{book} <b>Чёрный список:</b>\n{words}",
        "en": "{book} <b>Blacklist:</b>\n{words}",
    },
    "btn_links_on": {
        "uz": "Link filtri: ✅ Yoniq",
        "ru": "Фильтр ссылок: ✅ Вкл",
        "en": "Link filter: ✅ ON",
    },
    "btn_links_off": {
        "uz": "Link filtri: ⚪ O'chiq",
        "ru": "Фильтр ссылок: ⚪ Выкл",
        "en": "Link filter: ⚪ OFF",
    },
    "timeout_title": {
        "uz": "{timer} Tekshiruv muddati: <b>{min} daqiqa</b>\nYangi qiymatni tanlang:",
        "ru": "{timer} Срок проверки: <b>{min} мин</b>\nВыберите новое значение:",
        "en": "{timer} Verification timeout: <b>{min} min</b>\nChoose a new value:",
    },
    "timeout_set": {
        "uz": "{check} Muddat <b>{min} daqiqa</b>ga o'rnatildi.",
        "ru": "{check} Срок установлен: <b>{min} мин</b>.",
        "en": "{check} Timeout set to <b>{min} min</b>.",
    },
    "lang_title": {
        "uz": "{globe} Guruh tilini tanlang:",
        "ru": "{globe} Выберите язык группы:",
        "en": "{globe} Choose the group language:",
    },
    "lang_set": {
        "uz": "{check} Til o'rnatildi.",
        "ru": "{check} Язык установлен.",
        "en": "{check} Language set.",
    },
    # ── Buyruq menyusi tavsiflari (setMyCommands, emoji'siz) ──────────────────
    "cmd_start": {
        "uz": "Botni ishga tushirish",
        "ru": "Запустить бота",
        "en": "Start the bot",
    },
    "cmd_panel": {
        "uz": "Boshqaruv paneli",
        "ru": "Панель управления",
        "en": "Control panel",
    },
    "cmd_stats": {
        "uz": "Guruh statistikasi",
        "ru": "Статистика группы",
        "en": "Group statistics",
    },
    "cmd_setwelcome": {
        "uz": "Qabul xabarini sozlash",
        "ru": "Настроить приветствие",
        "en": "Set the welcome message",
    },
    "cmd_rules": {
        "uz": "Guruh qoidalari",
        "ru": "Правила группы",
        "en": "Group rules",
    },
    "cmd_setrules": {
        "uz": "Qoidalarni sozlash",
        "ru": "Настроить правила",
        "en": "Set the rules",
    },
    "cmd_ban": {
        "uz": "Foydalanuvchini ban qilish",
        "ru": "Забанить пользователя",
        "en": "Ban a user",
    },
    "cmd_mute": {"uz": "Ovozsiz qilish", "ru": "Заглушить", "en": "Mute a user"},
    "cmd_kick": {"uz": "Guruhdan chiqarish", "ru": "Исключить из группы", "en": "Kick a user"},
    "cmd_warn": {"uz": "Ogohlantirish berish", "ru": "Выдать предупреждение", "en": "Warn a user"},
    "cmd_del": {
        "uz": "Xabarni o'chirish (reply)",
        "ru": "Удалить сообщение (reply)",
        "en": "Delete a message (reply)",
    },
    "cmd_purge": {
        "uz": "Xabarlarni ommaviy o'chirish",
        "ru": "Массово удалить сообщения",
        "en": "Purge messages",
    },
    "cmd_modlog": {"uz": "Moderatsiya jurnali", "ru": "Журнал модерации", "en": "Moderation log"},
    "cmd_delreaction": {
        "uz": "Reaksiyani o'chirish (reply)",
        "ru": "Удалить реакцию (reply)",
        "en": "Delete a reaction (reply)",
    },
    "cmd_purgereactions": {
        "uz": "Reaksiyalarni tozalash",
        "ru": "Очистить реакции",
        "en": "Purge a user's reactions",
    },
    # ── W1: Mod Completion ───────────────────────────────────────────────────
    "mod_promoted": {
        "uz": "{check} {user} adminlikka ko'tarildi.",
        "ru": "{check} {user} назначен администратором.",
        "en": "{check} {user} promoted to admin.",
    },
    "mod_demoted": {
        "uz": "{check} {user} adminlikdan tushirildi.",
        "ru": "{check} {user} снят с администраторов.",
        "en": "{check} {user} demoted.",
    },
    "mod_adminlist_title": {
        "uz": "{shield} <b>Guruh adminlari</b>",
        "ru": "{shield} <b>Администраторы группы</b>",
        "en": "{shield} <b>Group admins</b>",
    },
    "mod_pinned": {
        "uz": "{check} Xabar pin qilindi.",
        "ru": "{check} Сообщение закреплено.",
        "en": "{check} Message pinned.",
    },
    "mod_unpinned": {
        "uz": "{check} Xabar yechildi.",
        "ru": "{check} Сообщение откреплено.",
        "en": "{check} Message unpinned.",
    },
    "mod_unpinall": {
        "uz": "{check} Barcha pinlar yechildi.",
        "ru": "{check} Все закреплённые сообщения откреплены.",
        "en": "{check} All pins removed.",
    },
    "mod_permapin_usage": {
        "uz": "Foydalanish: /permapin &lt;matn&gt;",
        "ru": "Использование: /permapin &lt;текст&gt;",
        "en": "Usage: /permapin &lt;text&gt;",
    },
    "mod_purge_marked": {
        "uz": "{check} Boshlang'ich belgilandi. Oxirgi xabarga reply qilib /purgeto yuboring.",
        "ru": "{check} Начало отмечено. Ответьте на последнее сообщение командой /purgeto.",
        "en": "{check} Start marked. Now reply to the last message with /purgeto.",
    },
    "mod_purge_from_needed": {
        "uz": "{cross} Avval /purgefrom bilan boshlang'ich xabarni belgilang.",
        "ru": "{cross} Сначала отметьте начало через /purgefrom.",
        "en": "{cross} Mark the start first with /purgefrom.",
    },
    "mod_warns_list": {
        "uz": "{book} {user} — ogohlantirishlar: <b>{n}/{limit}</b>\n{reasons}",
        "ru": "{book} {user} — предупреждения: <b>{n}/{limit}</b>\n{reasons}",
        "en": "{book} {user} — warnings: <b>{n}/{limit}</b>\n{reasons}",
    },
    "mod_warn_removed": {
        "uz": "{check} {user} — oxirgi ogohlantirish olib tashlandi ({n} qoldi).",
        "ru": "{check} {user} — последнее предупреждение снято (осталось {n}).",
        "en": "{check} {user} — last warning removed ({n} left).",
    },
    "mod_warns_reset": {
        "uz": "{check} {user} — barcha ogohlantirishlar tozalandi.",
        "ru": "{check} {user} — все предупреждения сброшены.",
        "en": "{check} {user} — all warnings reset.",
    },
    "mod_warncfg": {
        "uz": "{check} Warn {setting} → <b>{value}</b>.",
        "ru": "{check} Warn {setting} → <b>{value}</b>.",
        "en": "{check} Warn {setting} → <b>{value}</b>.",
    },
    "mod_warncfg_usage": {
        "uz": (
            "Foydalanish:\n/setwarnlimit &lt;1-20&gt;\n"
            "/setwarnmode &lt;mute|ban|kick&gt;\n/setwarntime &lt;30m|2h|1d|off&gt;"
        ),
        "ru": (
            "Использование:\n/setwarnlimit &lt;1-20&gt;\n"
            "/setwarnmode &lt;mute|ban|kick&gt;\n/setwarntime &lt;30m|2h|1d|off&gt;"
        ),
        "en": (
            "Usage:\n/setwarnlimit &lt;1-20&gt;\n"
            "/setwarnmode &lt;mute|ban|kick&gt;\n/setwarntime &lt;30m|2h|1d|off&gt;"
        ),
    },
    "report_alert": {
        "uz": "{shield} {reporter} adminlarni chaqirdi.",
        "ru": "{shield} {reporter} позвал администраторов.",
        "en": "{shield} {reporter} called the admins.",
    },
    "cmd_report": {
        "uz": "Adminlarni chaqirish",
        "ru": "Позвать администраторов",
        "en": "Call the admins",
    },
    "addreport_done": {
        "uz": "{check} {user} report-notify ro'yxatiga qo'shildi.",
        "ru": "{check} {user} добавлен в список уведомлений @admin.",
        "en": "{check} {user} added to @admin notify list.",
    },
    "delreport_done": {
        "uz": "{check} {user} report-notify ro'yxatidan o'chirildi.",
        "ru": "{check} {user} убран из списка уведомлений @admin.",
        "en": "{check} {user} removed from @admin notify list.",
    },
    "reportlist_empty": {
        "uz": "ℹ️ Ro'yxat bo'sh — @admin yozilganda faqat guruh yaratuvchisi xabar oladi.",
        "ru": "ℹ️ Список пуст — при @admin уведомляется только создатель группы.",
        "en": "ℹ️ List is empty — on @admin only the group creator gets notified.",
    },
    "reportlist_header": {
        "uz": "📋 @admin notify ro'yxati:",
        "ru": "📋 Список уведомлений @admin:",
        "en": "📋 @admin notify list:",
    },
    "cmd_adminlist": {
        "uz": "Adminlar ro'yxati",
        "ru": "Список администраторов",
        "en": "List admins",
    },
    "cmd_promote": {
        "uz": "Adminlikka ko'tarish",
        "ru": "Назначить админом",
        "en": "Promote to admin",
    },
    "cmd_admincache": {
        "uz": "Admin keshini yangilash",
        "ru": "Обновить кэш админов",
        "en": "Refresh admin cache",
    },
    "cmd_adminerror": {
        "uz": "Admin-xato xabari (on/off)",
        "ru": "Сообщение об ошибке (on/off)",
        "en": "Admin-error message (on/off)",
    },
    "cmd_anonadmin": {
        "uz": "Anonim adminlar (on/off)",
        "ru": "Анонимные админы (on/off)",
        "en": "Anonymous admins (on/off)",
    },
    "cmd_pin": {"uz": "Xabarni pin qilish", "ru": "Закрепить сообщение", "en": "Pin a message"},
    "cmd_warns": {
        "uz": "Ogohlantirishlarni ko'rish",
        "ru": "Посмотреть предупреждения",
        "en": "View warnings",
    },
    # ── W2: Locks ────────────────────────────────────────────────────────────
    "lock_usage": {
        "uz": "Foydalanish: /lock &lt;tur&gt; [tur...] — mavjud turlar: /locktypes",
        "ru": "Использование: /lock &lt;тип&gt; [тип...] — типы: /locktypes",
        "en": "Usage: /lock &lt;type&gt; [type...] — see /locktypes",
    },
    "lock_unknown": {
        "uz": "{cross} Noma'lum tur: {type}",
        "ru": "{cross} Неизвестный тип: {type}",
        "en": "{cross} Unknown type: {type}",
    },
    "lock_set": {
        "uz": "{lock} Qulflandi: <b>{types}</b>",
        "ru": "{lock} Заблокировано: <b>{types}</b>",
        "en": "{lock} Locked: <b>{types}</b>",
    },
    "lock_unset": {
        "uz": "{check} Qulf yechildi: <b>{types}</b>",
        "ru": "{check} Разблокировано: <b>{types}</b>",
        "en": "{check} Unlocked: <b>{types}</b>",
    },
    "locks_none": {
        "uz": "{book} Bu guruhda qulf yo'q.",
        "ru": "{book} В этой группе нет блокировок.",
        "en": "{book} No locks in this group.",
    },
    "locks_list": {
        "uz": "{lock} <b>Faol qulflar:</b> {locks}\n{bolt} Harakat: <b>{action}</b>",
        "ru": "{lock} <b>Активные блокировки:</b> {locks}\n{bolt} Действие: <b>{action}</b>",
        "en": "{lock} <b>Active locks:</b> {locks}\n{bolt} Action: <b>{action}</b>",
    },
    "locktypes_list": {
        "uz": "{book} <b>Mavjud qulf turlari:</b>\n{types}",
        "ru": "{book} <b>Доступные типы блокировок:</b>\n{types}",
        "en": "{book} <b>Available lock types:</b>\n{types}",
    },
    "lockaction_usage": {
        "uz": "Foydalanish: /lockaction &lt;delete|warn|mute|ban|kick&gt;",
        "ru": "Использование: /lockaction &lt;delete|warn|mute|ban|kick&gt;",
        "en": "Usage: /lockaction &lt;delete|warn|mute|ban|kick&gt;",
    },
    "lockaction_set": {
        "uz": "{check} Qulf harakati → <b>{action}</b>",
        "ru": "{check} Действие блокировки → <b>{action}</b>",
        "en": "{check} Lock action → <b>{action}</b>",
    },
    "cmd_lock": {
        "uz": "Kontent turini qulflash",
        "ru": "Заблокировать тип контента",
        "en": "Lock a content type",
    },
    "cmd_locks": {"uz": "Faol qulflar", "ru": "Активные блокировки", "en": "Active locks"},
    "btn_locks": {"uz": "Qulflar", "ru": "Блокировки", "en": "Locks"},
    # ── W3: Blocklist ────────────────────────────────────────────────────────
    "blocklist_list": {
        "uz": "{book} <b>Blocklist:</b>\n{items}",
        "ru": "{book} <b>Блоклист:</b>\n{items}",
        "en": "{book} <b>Blocklist:</b>\n{items}",
    },
    "blocklist_add_usage": {
        "uz": (
            "Foydalanish: /addblocklist &lt;pattern&gt; [{{action}}] [sabab]\n"
            "Typed: prefix: exact: lookalike: file: name: username: glob:\n"
            "Glob: * (0+) ? (1). Action: delete|warn|mute|ban|kick.\nRejimlar: {modes}"
        ),
        "ru": (
            "Использование: /addblocklist &lt;pattern&gt; [{{action}}] [причина]\n"
            "Typed: prefix: exact: lookalike: file: name: username: glob:\n"
            "Glob: * (0+) ? (1). Action: delete|warn|mute|ban|kick.\nРежимы: {modes}"
        ),
        "en": (
            "Usage: /addblocklist &lt;pattern&gt; [{{action}}] [reason]\n"
            "Typed: prefix: exact: lookalike: file: name: username: glob:\n"
            "Glob: * (0+) ? (1). Action: delete|warn|mute|ban|kick.\nModes: {modes}"
        ),
    },
    "blocklist_added": {
        "uz": "{check} Blocklistga qo'shildi: <code>{pattern}</code> [{mode}] → {action}",
        "ru": "{check} Добавлено в блоклист: <code>{pattern}</code> [{mode}] → {action}",
        "en": "{check} Added to blocklist: <code>{pattern}</code> [{mode}] → {action}",
    },
    "blocklistmode_usage": {
        "uz": "Foydalanish: /blocklistmode &lt;delete|warn|mute|ban|kick&gt;",
        "ru": "Использование: /blocklistmode &lt;delete|warn|mute|ban|kick&gt;",
        "en": "Usage: /blocklistmode &lt;delete|warn|mute|ban|kick&gt;",
    },
    "blocklistmode_set": {
        "uz": "{check} Blocklist standart harakati → <b>{action}</b>",
        "ru": "{check} Действие блоклиста по умолчанию → <b>{action}</b>",
        "en": "{check} Blocklist default action → <b>{action}</b>",
    },
    "cmd_blocklist": {"uz": "Blocklist ro'yxati", "ru": "Список блоклиста", "en": "Blocklist"},
    "locks_panel_title": {
        "uz": "{lock} <b>Qulflar</b>\nToggle qilish uchun bosing (barcha turlar: /locktypes):",
        "ru": "{lock} <b>Блокировки</b>\nНажмите для переключения (все типы: /locktypes):",
        "en": "{lock} <b>Locks</b>\nTap to toggle (all types: /locktypes):",
    },
    # ── W4: Captcha + Antiraid + Antiflood ───────────────────────────────────
    "captchamode_usage": {
        "uz": "Foydalanish: /captchamode &lt;slider|button|math&gt;",
        "ru": "Использование: /captchamode &lt;slider|button|math&gt;",
        "en": "Usage: /captchamode &lt;slider|button|math&gt;",
    },
    "captchamode_set": {
        "uz": "{check} Captcha turi → <b>{mode}</b>",
        "ru": "{check} Тип капчи → <b>{mode}</b>",
        "en": "{check} Captcha type → <b>{mode}</b>",
    },
    "antiraid_on": {
        "uz": "{shield} Antiraid YOQILDI — yangi so'rovlar {min} daqiqa avtomatik rad etiladi.",
        "ru": "{shield} Antiraid ВКЛ — новые заявки будут отклоняться {min} мин.",
        "en": "{shield} Antiraid ON — new requests auto-declined for {min} min.",
    },
    "antiraid_off": {
        "uz": "{check} Antiraid o'chirildi.",
        "ru": "{check} Antiraid выключен.",
        "en": "{check} Antiraid disabled.",
    },
    "antiraid_usage": {
        "uz": "Foydalanish: /antiraid [30m|2h|1d|off] (argumentsiz — standart muddat)",
        "ru": "Использование: /antiraid [30m|2h|1d|off] (без аргумента — срок по умолчанию)",
        "en": "Usage: /antiraid [30m|2h|1d|off] (no arg — default duration)",
    },
    "autoantiraid_usage": {
        "uz": "Foydalanish: /autoantiraid &lt;on|off&gt;",
        "ru": "Использование: /autoantiraid &lt;on|off&gt;",
        "en": "Usage: /autoantiraid &lt;on|off&gt;",
    },
    "autoantiraid_set": {
        "uz": "{check} Avto-antiraid: <b>{state}</b>",
        "ru": "{check} Авто-antiraid: <b>{state}</b>",
        "en": "{check} Auto-antiraid: <b>{state}</b>",
    },
    "setflood_usage": {
        "uz": "Foydalanish: /setflood &lt;3-100&gt; (oynadagi maks xabar)",
        "ru": "Использование: /setflood &lt;3-100&gt; (макс сообщений в окне)",
        "en": "Usage: /setflood &lt;3-100&gt; (max messages per window)",
    },
    "setflood_set": {
        "uz": "{check} Antiflood limiti → <b>{n}</b> xabar",
        "ru": "{check} Лимит антифлуда → <b>{n}</b> сообщений",
        "en": "{check} Antiflood limit → <b>{n}</b> messages",
    },
    "setfloodmode_usage": {
        "uz": "Foydalanish: /setfloodmode &lt;mute|ban|kick&gt;",
        "ru": "Использование: /setfloodmode &lt;mute|ban|kick&gt;",
        "en": "Usage: /setfloodmode &lt;mute|ban|kick&gt;",
    },
    "setfloodmode_set": {
        "uz": "{check} Antiflood harakati → <b>{action}</b>",
        "ru": "{check} Действие антифлуда → <b>{action}</b>",
        "en": "{check} Antiflood action → <b>{action}</b>",
    },
    "setfloodtimer_usage": {
        "uz": "Foydalanish: /setfloodtimer &lt;30m|2h|1d&gt;",
        "ru": "Использование: /setfloodtimer &lt;30m|2h|1d&gt;",
        "en": "Usage: /setfloodtimer &lt;30m|2h|1d&gt;",
    },
    "setfloodtimer_set": {
        "uz": "{check} Antiflood jazo muddati → <b>{dur}</b>",
        "ru": "{check} Срок наказания антифлуда → <b>{dur}</b>",
        "en": "{check} Antiflood punishment duration → <b>{dur}</b>",
    },
    "clearflood_done": {
        "uz": "{check} Antiflood global sozlamalarga qaytarildi.",
        "ru": "{check} Антифлуд сброшен на глобальные настройки.",
        "en": "{check} Antiflood reset to global defaults.",
    },
    "cmd_captchamode": {
        "uz": "Captcha turini sozlash",
        "ru": "Настроить тип капчи",
        "en": "Set captcha type",
    },
    "cmd_antiraid": {"uz": "Antiraid himoyasi", "ru": "Защита Antiraid", "en": "Antiraid guard"},
    # ── W5: Rich content (filter / goodbye / cleanwelcome) ───────────────────
    "filter_usage": {
        "uz": (
            "Foydalanish: /filter &lt;kalit&gt; &lt;javob&gt; — kalit uchraganda javob beradi.\n"
            "Typed: prefix: exact: glob: · Fillings: {{mention}} {{first}} {{chatname}}"
        ),
        "ru": (
            "Использование: /filter &lt;слово&gt; &lt;ответ&gt; — отвечает при совпадении.\n"
            "Typed: prefix: exact: glob: · Fillings: {{mention}} {{first}} {{chatname}}"
        ),
        "en": (
            "Usage: /filter &lt;keyword&gt; &lt;reply&gt; — replies when the keyword appears.\n"
            "Typed: prefix: exact: glob: · Fillings: {{mention}} {{first}} {{chatname}}"
        ),
    },
    "filter_added": {
        "uz": "{check} Filter qo'shildi: <code>{keyword}</code> [{mode}]",
        "ru": "{check} Фильтр добавлен: <code>{keyword}</code> [{mode}]",
        "en": "{check} Filter added: <code>{keyword}</code> [{mode}]",
    },
    "filter_removed": {
        "uz": "{check} Filter o'chirildi: <code>{keyword}</code>",
        "ru": "{check} Фильтр удалён: <code>{keyword}</code>",
        "en": "{check} Filter removed: <code>{keyword}</code>",
    },
    "filters_empty": {
        "uz": "{book} Bu guruhda filter yo'q.",
        "ru": "{book} В этой группе нет фильтров.",
        "en": "{book} No filters in this group.",
    },
    "filters_list": {
        "uz": "{book} <b>Filterlar:</b>\n{items}",
        "ru": "{book} <b>Фильтры:</b>\n{items}",
        "en": "{book} <b>Filters:</b>\n{items}",
    },
    "goodbye_saved": {
        "uz": "{check} Xayrlashuv xabari saqlandi.",
        "ru": "{check} Прощальное сообщение сохранено.",
        "en": "{check} Goodbye message saved.",
    },
    "goodbye_cleared": {
        "uz": "{check} Xayrlashuv xabari o'chirildi.",
        "ru": "{check} Прощальное сообщение удалено.",
        "en": "{check} Goodbye message cleared.",
    },
    "cleanwelcome_usage": {
        "uz": "Foydalanish: /cleanwelcome &lt;on|off&gt; (eski welcome'ni avtomatik o'chirish)",
        "ru": "Использование: /cleanwelcome &lt;on|off&gt; (удалять старое приветствие)",
        "en": "Usage: /cleanwelcome &lt;on|off&gt; (auto-delete the previous welcome)",
    },
    "cleanwelcome_set": {
        "uz": "{check} Eski welcome'ni tozalash: <b>{state}</b>",
        "ru": "{check} Очистка старого приветствия: <b>{state}</b>",
        "en": "{check} Clean previous welcome: <b>{state}</b>",
    },
    "cmd_filter": {"uz": "Kalit so'z filtri", "ru": "Фильтр по слову", "en": "Keyword filter"},
    # ── W6: Federations ──────────────────────────────────────────────────────
    "newfed_usage": {
        "uz": "Foydalanish: /newfed &lt;nom&gt;",
        "ru": "Использование: /newfed &lt;имя&gt;",
        "en": "Usage: /newfed &lt;name&gt;",
    },
    "newfed_created": {
        "uz": "{shield} Federatsiya yaratildi: <b>{name}</b>\nID: <code>{fid}</code>",
        "ru": "{shield} Федерация создана: <b>{name}</b>\nID: <code>{fid}</code>",
        "en": "{shield} Federation created: <b>{name}</b>\nID: <code>{fid}</code>",
    },
    "fed_id_usage": {
        "uz": "Foydalanish: fed ID'sini ko'rsating (yoki guruhni fedga ulang).",
        "ru": "Использование: укажите ID федерации (или привяжите чат к федерации).",
        "en": "Usage: provide a fed ID (or attach this chat to a fed).",
    },
    "fed_not_owner": {
        "uz": "{cross} Faqat federatsiya egasi bu amalni bajara oladi.",
        "ru": "{cross} Только владелец федерации может это сделать.",
        "en": "{cross} Only the federation owner can do this.",
    },
    "fed_not_found": {
        "uz": "{cross} Bunday federatsiya topilmadi.",
        "ru": "{cross} Федерация не найдена.",
        "en": "{cross} Federation not found.",
    },
    "fed_not_admin": {
        "uz": "{cross} Siz bu federatsiyada admin emassiz.",
        "ru": "{cross} Вы не администратор этой федерации.",
        "en": "{cross} You are not an admin of this federation.",
    },
    "fed_cant_admin": {
        "uz": "{cross} Fed adminini fban qilib bo'lmaydi.",
        "ru": "{cross} Нельзя fban администратора федерации.",
        "en": "{cross} Can't fban a federation admin.",
    },
    "delfed_done": {
        "uz": "{check} Federatsiya o'chirildi.",
        "ru": "{check} Федерация удалена.",
        "en": "{check} Federation deleted.",
    },
    "renamefed_usage": {
        "uz": "Foydalanish: /renamefed &lt;fed_id&gt; &lt;yangi nom&gt;",
        "ru": "Использование: /renamefed &lt;fed_id&gt; &lt;новое имя&gt;",
        "en": "Usage: /renamefed &lt;fed_id&gt; &lt;new name&gt;",
    },
    "renamefed_done": {
        "uz": "{check} Yangi nom: <b>{name}</b>",
        "ru": "{check} Новое имя: <b>{name}</b>",
        "en": "{check} Renamed to: <b>{name}</b>",
    },
    "myfeds_empty": {
        "uz": "{book} Sizda federatsiya yo'q.",
        "ru": "{book} У вас нет федераций.",
        "en": "{book} You own no federations.",
    },
    "myfeds_list": {
        "uz": "{shield} <b>Federatsiyalaringiz:</b>\n{items}",
        "ru": "{shield} <b>Ваши федерации:</b>\n{items}",
        "en": "{shield} <b>Your federations:</b>\n{items}",
    },
    "fedinfo": {
        "uz": (
            "{shield} <b>{name}</b>\nID: <code>{fid}</code>\nEga: <code>{owner}</code>\n"
            "Chatlar: <b>{chats}</b> · Banlar: <b>{bans}</b> · Obunalar: <b>{subs}</b>"
        ),
        "ru": (
            "{shield} <b>{name}</b>\nID: <code>{fid}</code>\nВладелец: <code>{owner}</code>\n"
            "Чаты: <b>{chats}</b> · Баны: <b>{bans}</b> · Подписки: <b>{subs}</b>"
        ),
        "en": (
            "{shield} <b>{name}</b>\nID: <code>{fid}</code>\nOwner: <code>{owner}</code>\n"
            "Chats: <b>{chats}</b> · Bans: <b>{bans}</b> · Subs: <b>{subs}</b>"
        ),
    },
    "joinfed_done": {
        "uz": "{check} Guruh <b>{name}</b> federatsiyasiga ulandi.",
        "ru": "{check} Чат привязан к федерации <b>{name}</b>.",
        "en": "{check} Chat joined federation <b>{name}</b>.",
    },
    "leavefed_done": {
        "uz": "{check} Guruh federatsiyadan chiqarildi.",
        "ru": "{check} Чат отвязан от федерации.",
        "en": "{check} Chat left the federation.",
    },
    "chatfed_none": {
        "uz": "{book} Bu guruh hech qaysi federatsiyada emas.",
        "ru": "{book} Этот чат не в федерации.",
        "en": "{book} This chat is not in any federation.",
    },
    "chatfed": {
        "uz": "{shield} Guruh federatsiyasi: <b>{name}</b> (<code>{fid}</code>)",
        "ru": "{shield} Федерация чата: <b>{name}</b> (<code>{fid}</code>)",
        "en": "{shield} Chat federation: <b>{name}</b> (<code>{fid}</code>)",
    },
    "fban_done": {
        "uz": "{check} {user} federatsiya bo'ylab ban qilindi.",
        "ru": "{check} {user} забанен по федерации.",
        "en": "{check} {user} banned across the federation.",
    },
    "unfban_done": {
        "uz": "{check} {user} fed banidan chiqarildi.",
        "ru": "{check} {user} разбанен в федерации.",
        "en": "{check} {user} unbanned from the federation.",
    },
    "fbanlist": {
        "uz": "{book} Federatsiyada <b>{n}</b> ta fedban bor.",
        "ru": "{book} В федерации <b>{n}</b> fedban'ов.",
        "en": "{book} <b>{n}</b> fedbans in this federation.",
    },
    "fbanstat_clean": {
        "uz": "{check} {user} bu federatsiyada banlanmagan.",
        "ru": "{check} {user} не забанен в этой федерации.",
        "en": "{check} {user} is not fbanned in this federation.",
    },
    "fbanstat_banned": {
        "uz": "{cross} {user} fed banlangan. Sabab: {reason}",
        "ru": "{cross} {user} забанен в федерации. Причина: {reason}",
        "en": "{cross} {user} is fbanned. Reason: {reason}",
    },
    "subfed_usage": {
        "uz": "Foydalanish: /subfed &lt;target_fed_id&gt;",
        "ru": "Использование: /subfed &lt;target_fed_id&gt;",
        "en": "Usage: /subfed &lt;target_fed_id&gt;",
    },
    "subfed_max": {
        "uz": "{cross} Maksimal {n} ta obuna.",
        "ru": "{cross} Максимум {n} подписок.",
        "en": "{cross} Maximum {n} subscriptions.",
    },
    "subfed_done": {
        "uz": "{check} Obuna qo'shildi.",
        "ru": "{check} Подписка добавлена.",
        "en": "{check} Subscription added.",
    },
    "unsubfed_done": {
        "uz": "{check} Obuna olib tashlandi.",
        "ru": "{check} Подписка удалена.",
        "en": "{check} Subscription removed.",
    },
    "fedsubs_empty": {
        "uz": "{book} Obunalar yo'q.",
        "ru": "{book} Подписок нет.",
        "en": "{book} No subscriptions.",
    },
    "fedsubs_list": {
        "uz": "{book} <b>Obunalar:</b>\n{items}",
        "ru": "{book} <b>Подписки:</b>\n{items}",
        "en": "{book} <b>Subscriptions:</b>\n{items}",
    },
    "fedpromote_done": {
        "uz": "{check} {user} fed admin qilindi.",
        "ru": "{check} {user} назначен админом федерации.",
        "en": "{check} {user} promoted to fed admin.",
    },
    "feddemote_done": {
        "uz": "{check} {user} fed adminlikdan olindi.",
        "ru": "{check} {user} снят с админов федерации.",
        "en": "{check} {user} demoted from fed admin.",
    },
    "setfedlog_done": {
        "uz": "{check} Bu guruh fed log kanali qilindi.",
        "ru": "{check} Этот чат назначен лог-каналом федерации.",
        "en": "{check} This chat set as the federation log.",
    },
    "cmd_newfed": {
        "uz": "Federatsiya yaratish",
        "ru": "Создать федерацию",
        "en": "Create federation",
    },
    "cmd_fban": {"uz": "Fed bo'ylab ban", "ru": "Бан по федерации", "en": "Federation ban"},
    # ── W7: Admin UX ─────────────────────────────────────────────────────────
    "approve_done": {
        "uz": "{check} {user} ishonchli (approved) qilindi.",
        "ru": "{check} {user} добавлен в доверенные.",
        "en": "{check} {user} approved (trusted).",
    },
    "unapprove_done": {
        "uz": "{check} {user} ishonchlilar ro'yxatidan olindi.",
        "ru": "{check} {user} удалён из доверенных.",
        "en": "{check} {user} unapproved.",
    },
    "approval_yes": {
        "uz": "{check} {user} — ishonchli (filtrlardan ozod).",
        "ru": "{check} {user} — доверенный (без фильтров).",
        "en": "{check} {user} is approved (filter-exempt).",
    },
    "approval_no": {
        "uz": "{cross} {user} ishonchli emas.",
        "ru": "{cross} {user} не доверенный.",
        "en": "{cross} {user} is not approved.",
    },
    "approved_empty": {
        "uz": "{book} Ishonchli foydalanuvchilar yo'q.",
        "ru": "{book} Нет доверенных пользователей.",
        "en": "{book} No approved users.",
    },
    "approved_list": {
        "uz": "{book} <b>Ishonchli userlar:</b> {items}",
        "ru": "{book} <b>Доверенные:</b> {items}",
        "en": "{book} <b>Approved users:</b> {items}",
    },
    "disable_usage": {
        "uz": "Foydalanish: /disable &lt;buyruq&gt;\nO'chsa bo'ladi: {cmds}",
        "ru": "Использование: /disable &lt;команда&gt;\nМожно: {cmds}",
        "en": "Usage: /disable &lt;command&gt;\nDisableable: {cmds}",
    },
    "disable_done": {
        "uz": "{check} <code>{cmd}</code> o'chirildi (non-adminlar uchun).",
        "ru": "{check} <code>{cmd}</code> отключена (для не-админов).",
        "en": "{check} <code>{cmd}</code> disabled (for non-admins).",
    },
    "enable_done": {
        "uz": "{check} <code>{cmd}</code> qayta yoqildi.",
        "ru": "{check} <code>{cmd}</code> снова включена.",
        "en": "{check} <code>{cmd}</code> re-enabled.",
    },
    "disabled_empty": {
        "uz": "{book} O'chirilgan buyruq yo'q.",
        "ru": "{book} Нет отключённых команд.",
        "en": "{book} No disabled commands.",
    },
    "disabled_list": {
        "uz": "{book} <b>O'chirilgan:</b> {items}",
        "ru": "{book} <b>Отключены:</b> {items}",
        "en": "{book} <b>Disabled:</b> {items}",
    },
    "disableable_list": {
        "uz": "{book} <b>O'chsa bo'ladigan buyruqlar:</b>\n{items}",
        "ru": "{book} <b>Отключаемые команды:</b>\n{items}",
        "en": "{book} <b>Disableable commands:</b>\n{items}",
    },
    "actiontopic_set": {
        "uz": "{check} Harakat topic'i o'rnatildi (thread {tid}).",
        "ru": "{check} Топик действий установлен (thread {tid}).",
        "en": "{check} Action topic set (thread {tid}).",
    },
    "export_done": {
        "uz": "{check} Sozlamalar eksport qilindi (JSON).",
        "ru": "{check} Настройки экспортированы (JSON).",
        "en": "{check} Settings exported (JSON).",
    },
    "import_usage": {
        "uz": "Eksport JSON'iga reply qilib /import yuboring.",
        "ru": "Ответьте на JSON-экспорт командой /import.",
        "en": "Reply to an export JSON with /import.",
    },
    "import_bad": {
        "uz": "{cross} JSON noto'g'ri yoki o'qib bo'lmadi.",
        "ru": "{cross} Неверный или нечитаемый JSON.",
        "en": "{cross} Invalid or unreadable JSON.",
    },
    "import_done": {
        "uz": "{check} Sozlamalar import qilindi.",
        "ru": "{check} Настройки импортированы.",
        "en": "{check} Settings imported.",
    },
    "reset_done": {
        "uz": "{check} Guruh sozlamalari tozalandi.",
        "ru": "{check} Настройки группы сброшены.",
        "en": "{check} Group settings reset.",
    },
    "privacy_group": {
        "uz": (
            "{shield} <b>Sizning ma'lumotlaringiz (shu guruh):</b>\n"
            "Faol ogohlantirishlar: <b>{warns}</b>\nIshonchli: {approved}\n"
            "VectorGuard faqat moderatsiya uchun zarur minimal ma'lumotni saqlaydi."
        ),
        "ru": (
            "{shield} <b>Ваши данные (эта группа):</b>\n"
            "Активные предупреждения: <b>{warns}</b>\nДоверенный: {approved}\n"
            "VectorGuard хранит только необходимый для модерации минимум."
        ),
        "en": (
            "{shield} <b>Your data (this group):</b>\n"
            "Active warnings: <b>{warns}</b>\nApproved: {approved}\n"
            "VectorGuard stores only the minimum needed for moderation."
        ),
    },
    "privacy_dm": {
        "uz": "{shield} Fed banlaringiz soni: <b>{fbans}</b>\nMa'lumot faqat moderatsiya uchun.",
        "ru": "{shield} Ваших fed-банов: <b>{fbans}</b>\nДанные только для модерации.",
        "en": "{shield} Your fed bans: <b>{fbans}</b>\nData is for moderation only.",
    },
    "cmd_approve": {"uz": "Ishonchli qilish", "ru": "Сделать доверенным", "en": "Approve a user"},
    "cmd_export": {"uz": "Sozlamalarni eksport", "ru": "Экспорт настроек", "en": "Export settings"},
    "cmd_privacy": {
        "uz": "Maxfiylik / ma'lumotlarim",
        "ru": "Приватность / мои данные",
        "en": "Privacy / my data",
    },
    # ── W8: Monetizatsiya ────────────────────────────────────────────────────
    "tier_limit": {
        "uz": (
            "{cross} <b>{item}</b> limitiga yetdingiz (Free tarif). "
            "Ko'proq uchun /upgrade — Core yoki Premium."
        ),
        "ru": (
            "{cross} Достигнут лимит <b>{item}</b> (тариф Free). Больше — /upgrade (Core/Premium)."
        ),
        "en": (
            "{cross} <b>{item}</b> limit reached (Free tier). Use /upgrade for Core or Premium."
        ),
    },
    "subscription": {
        "uz": (
            "{shield} <b>Tarif:</b> {tier}\nAmal qiladi: <b>{until}</b>\n"
            "Limitlar — blocklist: {blocklist} · filter: {filters} · lock: {locks}"
        ),
        "ru": (
            "{shield} <b>Тариф:</b> {tier}\nДействует до: <b>{until}</b>\n"
            "Лимиты — блоклист: {blocklist} · фильтр: {filters} · лок: {locks}"
        ),
        "en": (
            "{shield} <b>Tier:</b> {tier}\nValid until: <b>{until}</b>\n"
            "Limits — blocklist: {blocklist} · filters: {filters} · locks: {locks}"
        ),
    },
    "upgrade_intro": {
        "uz": (
            "{bolt} <b>VectorGuard tariflari</b>\n\n"
            "Core — kengaytirilgan limitlar.\nPremium — deyarli cheksiz + white-label clone.\n\n"
            "Telegram Stars bilan to'lang:"
        ),
        "ru": (
            "{bolt} <b>Тарифы VectorGuard</b>\n\n"
            "Core — расширенные лимиты.\nPremium — почти без лимитов + white-label clone.\n\n"
            "Оплата через Telegram Stars:"
        ),
        "en": (
            "{bolt} <b>VectorGuard tiers</b>\n\n"
            "Core — expanded limits.\nPremium — near-unlimited + white-label clone.\n\n"
            "Pay with Telegram Stars:"
        ),
    },
    "invoice_title": {
        "uz": "VectorGuard {tier}",
        "ru": "VectorGuard {tier}",
        "en": "VectorGuard {tier}",
    },
    "invoice_desc": {
        "uz": "{tier} tarifi — {days} kun. Kengaytirilgan limitlar va imkoniyatlar.",
        "ru": "Тариф {tier} — {days} дней. Расширенные лимиты и возможности.",
        "en": "{tier} tier — {days} days. Expanded limits and features.",
    },
    "paid_ok": {
        "uz": "{check} To'lov qabul qilindi! Tarif: <b>{tier}</b> ({until} gacha).",
        "ru": "{check} Оплата принята! Тариф: <b>{tier}</b> (до {until}).",
        "en": "{check} Payment received! Tier: <b>{tier}</b> (until {until}).",
    },
    "starbalance": {
        "uz": "{star} <b>Bot Stars balansi:</b> {amount} ⭐",
        "ru": "{star} <b>Баланс Stars бота:</b> {amount} ⭐",
        "en": "{star} <b>Bot Star balance:</b> {amount} ⭐",
    },
    "cmd_starbalance": {
        "uz": "Stars balansi (ROOT)",
        "ru": "Баланс Stars (ROOT)",
        "en": "Star balance (ROOT)",
    },
    "clone_premium_only": {
        "uz": "{cross} /clone faqat Premium tarif uchun. /upgrade bilan yoqing.",
        "ru": "{cross} /clone только для Premium. Оформите через /upgrade.",
        "en": "{cross} /clone is Premium-only. Enable it via /upgrade.",
    },
    "clone_info": {
        "uz": (
            "{shield} <b>White-label clone</b>\nO'z tokeningiz + brendingiz bilan alohida bot. "
            "To'liq provisioning multi-tenant platforma orqali — jamoamiz bog'lanadi."
        ),
        "ru": (
            "{shield} <b>White-label clone</b>\nОтдельный бот с вашим токеном и брендом. "
            "Полный provisioning через мультитенант-платформу — команда свяжется с вами."
        ),
        "en": (
            "{shield} <b>White-label clone</b>\nA separate bot with your token and branding. "
            "Full provisioning via the multi-tenant platform — our team will reach out."
        ),
    },
    "clone_dm_setup": {
        "uz": "{robot} White-label klon shaxsiy xabarda sozlanadi — menga DM'da /clone yuboring.",
        "ru": "{robot} White-label клон настраивается в личке — отправьте мне /clone в ЛС.",
        "en": "{robot} The white-label clone is set up in DM — send me /clone in a direct message.",
    },
    "clone_not_allowed": {
        "uz": "{cross} Bu funksiya Premium uchun. Premium guruh egasi bo'ling yoki /upgrade.",
        "ru": "{cross} Функция для Premium. Станьте владельцем Premium-группы или /upgrade.",
        "en": "{cross} This is a Premium feature. Own a Premium group or use /upgrade.",
    },
    "clone_request": {
        "uz": (
            "{robot} <b>O'z botingizni VectorGuard kloniga aylantiring</b>\n\n"
            "Quyidagi tugma orqali yangi bot yarating (yoki mavjudini tanlang) va menga "
            "boshqaruvni bering. So'ng u VectorGuard'ning TO'LIQ imkoniyatlari bilan ishlaydi."
        ),
        "ru": (
            "{robot} <b>Превратите свой бот в клон VectorGuard</b>\n\n"
            "Кнопкой ниже создайте нового бота (или выберите существующего) и передайте мне "
            "управление. Затем он заработает со ВСЕМИ возможностями VectorGuard."
        ),
        "en": (
            "{robot} <b>Turn your own bot into a VectorGuard clone</b>\n\n"
            "Use the button below to create a new bot (or pick an existing one) and grant me "
            "management. It will then run with the FULL VectorGuard feature set."
        ),
    },
    "btn_clone_request": {
        "uz": "🤖 Bot yaratish / ulash",
        "ru": "🤖 Создать / подключить бота",
        "en": "🤖 Create / connect a bot",
    },
    "clone_done": {
        "uz": (
            "{check} <b>Klon ishga tushdi:</b> @{username}\n"
            "Endi u VectorGuard kabi to'liq ishlaydi."
        ),
        "ru": (
            "{check} <b>Клон запущен:</b> @{username}\n"
            "Теперь он работает как полноценный VectorGuard."
        ),
        "en": (
            "{check} <b>Clone is live:</b> @{username}\n"
            "It now runs with the full VectorGuard feature set."
        ),
    },
    "clone_failed": {
        "uz": "{cross} Klonni sozlab bo'lmadi. Keyinroq qayta urinib ko'ring.",
        "ru": "{cross} Не удалось настроить клон. Попробуйте позже.",
        "en": "{cross} Could not set up the clone. Please try again later.",
    },
    "clone_pending": {
        "uz": (
            "{hourglass} Klon saqlandi, lekin hozircha to'liq faollashmadi "
            "(webhook). Bir ozdan so'ng qayta /clone qiling."
        ),
        "ru": (
            "{hourglass} Клон сохранён, но пока не активирован полностью "
            "(webhook). Повторите /clone чуть позже."
        ),
        "en": (
            "{hourglass} Clone saved but not fully activated yet (webhook). "
            "Please run /clone again shortly."
        ),
    },
    "cmd_clone": {
        "uz": "White-label klon (Premium)",
        "ru": "White-label клон (Premium)",
        "en": "White-label clone (Premium)",
    },
    "connect_dm_only": {
        "uz": "{link} /connect faqat shaxsiy xabarda ishlaydi.",
        "ru": "{link} /connect работает только в личных сообщениях.",
        "en": "{link} /connect works only in a direct message.",
    },
    "connect_usage": {
        "uz": "{link} Foydalanish: /connect @guruh yoki /connect <id> (admin bo'lishingiz shart).",
        "ru": "{link} Использование: /connect @группа или /connect <id> (вы должны быть админом).",
        "en": "{link} Usage: /connect @group or /connect <group_id> (you must be an admin).",
    },
    "connect_notfound": {
        "uz": "{cross} Guruh topilmadi.",
        "ru": "{cross} Группа не найдена.",
        "en": "{cross} Group not found.",
    },
    "connect_not_admin": {
        "uz": "{cross} Siz bu guruhda admin emassiz.",
        "ru": "{cross} Вы не админ в этой группе.",
        "en": "{cross} You are not an admin in that group.",
    },
    "connection_none": {
        "uz": "{link} Hech qaysi guruhga ulanmagansiz. /connect @guruh bilan ulaning.",
        "ru": "{link} Нет подключённой группы. Подключитесь через /connect @группа.",
        "en": "{link} No connected group. Connect with /connect @group.",
    },
    "disconnect_done": {
        "uz": "{check} Ulanish uzildi.",
        "ru": "{check} Подключение разорвано.",
        "en": "{check} Disconnected.",
    },
    "cmd_upgrade": {"uz": "Tarifni oshirish", "ru": "Повысить тариф", "en": "Upgrade tier"},
    "cmd_subscription": {"uz": "Mening tarifim", "ru": "Мой тариф", "en": "My subscription"},
    # ── Onboarding: /start tugmalari + help + premium info + forgetme ─────────
    "btn_premium": {"uz": "Premium", "ru": "Premium", "en": "Premium"},
    "btn_clone": {"uz": "O'z botingiz", "ru": "Свой бот", "en": "Your own bot"},
    "btn_news": {"uz": "Yangiliklar", "ru": "Новости", "en": "News"},
    "btn_help": {"uz": "Yordam", "ru": "Помощь", "en": "Help"},
    "btn_privacy": {"uz": "Maxfiylik", "ru": "Приватность", "en": "Privacy"},
    "start_premium_info": {
        "uz": (
            "{bolt} <b>VectorGuard tariflari</b>\n\n"
            "<b>Free</b> — asosiy himoya (slider captcha, welcome, moderatsiya).\n"
            "<b>Core</b> {star}{core} Stars/oy — kengaytirilgan limitlar "
            "(blocklist/filter ×10, lock ×5).\n"
            "<b>Premium</b> {star}{premium} Stars/oy — deyarli cheksiz + white-label clone.\n\n"
            "Yoqish: guruhingizda <code>/upgrade</code> yozing."
        ),
        "ru": (
            "{bolt} <b>Тарифы VectorGuard</b>\n\n"
            "<b>Free</b> — базовая защита.\n"
            "<b>Core</b> {star}{core} Stars/мес — расширенные лимиты "
            "(blocklist/filter ×10, lock ×5).\n"
            "<b>Premium</b> {star}{premium} Stars/мес — почти без лимитов + white-label clone.\n\n"
            "Включить: в вашей группе напишите <code>/upgrade</code>."
        ),
        "en": (
            "{bolt} <b>VectorGuard tiers</b>\n\n"
            "<b>Free</b> — core protection.\n"
            "<b>Core</b> {star}{core} Stars/mo — expanded limits "
            "(blocklist/filter ×10, lock ×5).\n"
            "<b>Premium</b> {star}{premium} Stars/mo — near-unlimited + white-label clone.\n\n"
            "Enable: run <code>/upgrade</code> in your group."
        ),
    },
    "start_clone_info": {
        "uz": (
            "{shield} <b>White-label clone (Premium)</b>\n\n"
            "O'z tokeningiz + brendingiz bilan alohida VectorGuard — mustaqil bot, "
            "sizning nomingiz ostida.\n\n"
            "Premium tarifda ochiladi (guruhingizda <code>/upgrade</code> → Premium), "
            "so'ng <code>/clone</code>. To'liq provisioning — jamoamiz bog'lanadi."
        ),
        "ru": (
            "{shield} <b>White-label clone (Premium)</b>\n\n"
            "Отдельный VectorGuard с вашим токеном и брендом.\n\n"
            "Доступен на Premium (<code>/upgrade</code> → Premium), затем <code>/clone</code>."
        ),
        "en": (
            "{shield} <b>White-label clone (Premium)</b>\n\n"
            "A separate VectorGuard with your own token and branding.\n\n"
            "Available on Premium (<code>/upgrade</code> → Premium), then <code>/clone</code>."
        ),
    },
    "help_text": {
        "uz": (
            "{book} <b>VectorGuard — buyruqlar</b>\n\n"
            "<b>Moderatsiya:</b> /ban /unban /mute /unmute /kick /tban /tmute "
            "/warn /unwarn /warns /del /purge /promote /demote /adminlist /pin /report /modlog\n"
            "<b>Reaksiya:</b> /delreaction /purgereactions\n"
            "<b>Locks:</b> /lock /unlock /locks /locktypes /lockaction\n"
            "<b>Blocklist:</b> /blocklist /addblocklist /unblocklist /blocklistmode\n"
            "<b>Filter/Note:</b> /filter /stop /filters /save /get /notes\n"
            "<b>Xavfsizlik:</b> /captchamode /antiraid /autoantiraid /setflood /approve\n"
            "<b>Federatsiya:</b> /newfed /fban /unfban /joinfed /fedinfo /myfeds\n"
            "<b>Sozlama:</b> /panel /setwelcome /setrules /setgoodbye /cleanwelcome "
            "/export /import /disable\n"
            "<b>Tarif:</b> /upgrade /subscription /clone\n"
            "<b>Maxfiylik:</b> /privacy /policy /getdata /forgetme\n\n"
            "To'liq qo'llanma: \"Qanday ishlaydi\" tugmasi."
        ),
        "ru": (
            "{book} <b>VectorGuard — команды</b>\n\n"
            "<b>Модерация:</b> /ban /unban /mute /unmute /kick /tban /tmute "
            "/warn /unwarn /warns /del /purge /promote /demote /adminlist /pin /report /modlog\n"
            "<b>Реакции:</b> /delreaction /purgereactions\n"
            "<b>Locks:</b> /lock /unlock /locks /locktypes /lockaction\n"
            "<b>Blocklist:</b> /blocklist /addblocklist /unblocklist /blocklistmode\n"
            "<b>Фильтры:</b> /filter /stop /filters /save /get /notes\n"
            "<b>Защита:</b> /captchamode /antiraid /autoantiraid /setflood /approve\n"
            "<b>Федерации:</b> /newfed /fban /unfban /joinfed /fedinfo /myfeds\n"
            "<b>Настройки:</b> /panel /setwelcome /setrules /setgoodbye /cleanwelcome "
            "/export /import /disable\n"
            "<b>Тариф:</b> /upgrade /subscription /clone\n"
            "<b>Приватность:</b> /privacy /policy /getdata /forgetme\n\n"
            "Полное руководство — кнопка «Как это работает»."
        ),
        "en": (
            "{book} <b>VectorGuard — commands</b>\n\n"
            "<b>Moderation:</b> /ban /unban /mute /unmute /kick /tban /tmute "
            "/warn /unwarn /warns /del /purge /promote /demote /adminlist /pin /report /modlog\n"
            "<b>Reactions:</b> /delreaction /purgereactions\n"
            "<b>Locks:</b> /lock /unlock /locks /locktypes /lockaction\n"
            "<b>Blocklist:</b> /blocklist /addblocklist /unblocklist /blocklistmode\n"
            "<b>Filter/Note:</b> /filter /stop /filters /save /get /notes\n"
            "<b>Security:</b> /captchamode /antiraid /autoantiraid /setflood /approve\n"
            "<b>Federations:</b> /newfed /fban /unfban /joinfed /fedinfo /myfeds\n"
            "<b>Settings:</b> /panel /setwelcome /setrules /setgoodbye /cleanwelcome "
            "/export /import /disable\n"
            "<b>Tier:</b> /upgrade /subscription /clone\n"
            "<b>Privacy:</b> /privacy /policy /getdata /forgetme\n\n"
            'Full guide: the "How it works" button.'
        ),
    },
    "cmd_help": {"uz": "Buyruqlar ro'yxati", "ru": "Список команд", "en": "Command list"},
    # ── /forgetme (to'liq ma'lumot o'chirish) ────────────────────────────────
    "forgetme_confirm": {
        "uz": (
            "{shield} <b>Ma'lumotlaringizni o'chirmoqchimisiz?</b>\n\n"
            "Quyidagilar o'chiriladi:\n"
            "• Guruhlardagi ishonchli (oq ro'yxat) statusingiz\n"
            "• Qo'shilish so'rovlari tarixingiz\n"
            "• Siz EGASI bo'lgan federatsiyalar (to'liq)\n"
            "• Federatsiya-admin rollaringiz\n"
            "• Siz bergan federatsiya banlari\n\n"
            "Xavfsizlik yozuvlari QOLADI: ogohlantirishlar, moderatsiya jurnali "
            "va sizga qarshi federatsiya banlari.\n"
            "Bu amalni <b>ortga qaytarib bo'lmaydi</b>."
        ),
        "ru": (
            "{shield} <b>Удалить ваши данные?</b>\n\n"
            "Будут удалены:\n"
            "• Ваш статус доверенного (белый список) в группах\n"
            "• История ваших заявок на вступление\n"
            "• Федерации, которыми вы ВЛАДЕЕТЕ (полностью)\n"
            "• Ваши роли администратора федерации\n"
            "• Наложенные вами федерация-баны\n\n"
            "Записи безопасности ОСТАЮТСЯ: предупреждения, журнал модерации "
            "и федерация-баны против вас.\n"
            "Действие <b>необратимо</b>."
        ),
        "en": (
            "{shield} <b>Delete your data?</b>\n\n"
            "This will remove:\n"
            "• Your trusted (whitelist) status in groups\n"
            "• Your join-request history\n"
            "• Federations you OWN (entirely)\n"
            "• Your federation-admin roles\n"
            "• Federation bans you issued\n\n"
            "Safety records STAY: warnings, the moderation log, "
            "and federation bans against you.\n"
            "This <b>cannot be undone</b>."
        ),
    },
    "btn_forgetme_yes": {
        "uz": "Ha, hammasini o'chir",
        "ru": "Да, удалить всё",
        "en": "Yes, delete everything",
    },
    "btn_forgetme_no": {"uz": "Yo'q, bekor qil", "ru": "Нет, отмена", "en": "No, cancel"},
    "forgetme_done": {
        "uz": "{check} Ma'lumotlaringiz o'chirildi (approval {ap} · fed {fed} · fedban {fb}).",
        "ru": "{check} Ваши данные удалены (approvals {ap} · fed {fed} · fedban {fb}).",
        "en": "{check} Your data was deleted (approvals {ap} · feds {fed} · fedbans {fb}).",
    },
    "forgetme_cancel": {
        "uz": "{check} Bekor qilindi — hech narsa o'chirilmadi.",
        "ru": "{check} Отменено — ничего не удалено.",
        "en": "{check} Cancelled — nothing was deleted.",
    },
    "cmd_forgetme": {
        "uz": "Ma'lumotlarimni o'chirish",
        "ru": "Удалить мои данные",
        "en": "Delete my data",
    },
    "cmd_policy": {
        "uz": "Maxfiylik siyosati",
        "ru": "Политика конфиденциальности",
        "en": "Privacy policy",
    },
    "cmd_getdata": {
        "uz": "Ma'lumotlarimni yuklash",
        "ru": "Выгрузить мои данные",
        "en": "Export my data",
    },
    "getdata_dm_only": {
        "uz": "{shield} Bu buyruq — shaxsiy. Ma'lumotlaringiz guruhga chiqmasligi uchun "
        "menga <b>shaxsiy xabarda</b> /getdata yuboring.",
        "ru": "{shield} Эта команда — личная. Чтобы ваши данные не попали в группу, "
        "отправьте /getdata мне <b>в личных сообщениях</b>.",
        "en": "{shield} This command is private. To keep your data out of the group, "
        "send /getdata to me in a <b>direct message</b>.",
    },
    # Callback alert (guruhda bosilsa — matnsiz, faqat popup): maxfiylik markazi DM-only
    "privacy_dm_only_alert": {
        "uz": "Maxfiylik markazini shaxsiy xabarda oching — bu yerda ma'lumotlaringiz "
        "hammaga ochilib qolmasin.",
        "ru": "Откройте центр приватности в личных сообщениях — чтобы ваши данные "
        "не стали видны всей группе.",
        "en": "Open the privacy center in a direct message — so your data isn't "
        "exposed to the whole group.",
    },
    # ── Anti-reklama ─────────────────────────────────────────────────────────
    "antiad_warning": {
        "uz": "{warning} {user}, bu xabar reklama sifatida baholandi.\n\n"
        "{timer} <b>{sec} soniya</b> ichida o'zingiz o'chiring — shunda hech qanday "
        "chora ko'rilmaydi. Aks holda xabar o'chiriladi va ogohlantirish beriladi.",
        "ru": "{warning} {user}, это сообщение расценено как реклама.\n\n"
        "{timer} Удалите его самостоятельно в течение <b>{sec} сек</b> — тогда никаких "
        "мер не будет. Иначе сообщение удалим и выдадим предупреждение.",
        "en": "{warning} {user}, this message was flagged as an ad.\n\n"
        "{timer} Delete it yourself within <b>{sec}s</b> — then nothing happens. "
        "Otherwise the message will be removed and you'll get a warning.",
    },
    "antiad_forgiven": {
        "uz": "{check} Rahmat — xabar o'chirildi, hech qanday chora ko'rilmadi.",
        "ru": "{check} Спасибо — сообщение удалено, меры не приняты.",
        "en": "{check} Thanks — message removed, no action taken.",
    },
    "antiad_enforced": {
        "uz": "{shield} {user} — reklama xabari o'chirildi.",
        "ru": "{shield} {user} — рекламное сообщение удалено.",
        "en": "{shield} {user} — ad message removed.",
    },
    "antiad_on": {
        "uz": "{check} Anti-reklama YOQILDI. Sozlash: /antiadlevel, /antiadmode, /antiadgrace. "
        "O'rgatish: xabarga reply qilib /spam yoki /notspam.",
        "ru": "{check} Антиреклама ВКЛЮЧЕНА. Настройка: /antiadlevel, /antiadmode, "
        "/antiadgrace. Обучение: ответом на сообщение /spam или /notspam.",
        "en": "{check} Anti-ad ENABLED. Tune: /antiadlevel, /antiadmode, /antiadgrace. "
        "Train: reply to a message with /spam or /notspam.",
    },
    "antiad_off": {
        "uz": "{cross} Anti-reklama o'chirildi.",
        "ru": "{cross} Антиреклама выключена.",
        "en": "{cross} Anti-ad disabled.",
    },
    "antiad_on_short": {"uz": "yoqilgan", "ru": "включена", "en": "on"},
    "antiad_off_short": {"uz": "o'chiq", "ru": "выключена", "en": "off"},
    "allowchannel_usage": {
        "uz": "{cross} Kanal postiga REPLY qiling yoki @username/id bering.\n"
        "Misol: <code>/allowchannel @kanal</code>",
        "ru": "{cross} Ответьте на пост канала или укажите @username/id.\n"
        "Пример: <code>/allowchannel @channel</code>",
        "en": "{cross} Reply to a channel post or pass @username/id.\n"
        "Example: <code>/allowchannel @channel</code>",
    },
    "allowchannel_done": {
        "uz": "{check} «{title}» oq ro'yxatga qo'shildi — postlari/forwardlari endi "
        "reklama/link/lock filtridan ozod.",
        "ru": "{check} «{title}» добавлен в белый список — его посты/форварды больше не "
        "фильтруются (реклама/ссылки/локи).",
        "en": "{check} “{title}” whitelisted — its posts/forwards are now exempt from "
        "the ad/link/lock filters.",
    },
    "allowchannel_removed": {
        "uz": "{check} Kanal oq ro'yxatdan olib tashlandi.",
        "ru": "{check} Канал удалён из белого списка.",
        "en": "{check} Channel removed from the whitelist.",
    },
    "allowchannels_empty": {
        "uz": "{clipboard} Oq ro'yxatda kanal yo'q. Qo'shish: /allowchannel",
        "ru": "{clipboard} В белом списке нет каналов. Добавить: /allowchannel",
        "en": "{clipboard} No whitelisted channels. Add one with /allowchannel",
    },
    "allowchannels_title": {
        "uz": "{clipboard} <b>Oq ro'yxatdagi kanallar</b>",
        "ru": "{clipboard} <b>Каналы в белом списке</b>",
        "en": "{clipboard} <b>Whitelisted channels</b>",
    },
    "antiad_bad_mode": {
        "uz": "{cross} Noto'g'ri rejim. Mavjud: {modes}\nMisol: <code>/antiadmode warn</code>",
        "ru": "{cross} Неверный режим. Доступно: {modes}\nПример: <code>/antiadmode warn</code>",
        "en": "{cross} Invalid mode. Available: {modes}\nExample: <code>/antiadmode warn</code>",
    },
    "antiad_mode_set": {
        "uz": "{check} Anti-reklama harakati: <b>{mode}</b>",
        "ru": "{check} Действие антирекламы: <b>{mode}</b>",
        "en": "{check} Anti-ad action: <b>{mode}</b>",
    },
    "antiad_bad_level": {
        "uz": "{cross} Chegara 0–100 oralig'ida bo'lishi kerak.\n"
        "Misol: <code>/antiadlevel 60</code> (past = qattiqroq)",
        "ru": "{cross} Порог должен быть от 0 до 100.\n"
        "Пример: <code>/antiadlevel 60</code> (ниже = строже)",
        "en": "{cross} Threshold must be 0–100.\n"
        "Example: <code>/antiadlevel 60</code> (lower = stricter)",
    },
    "antiad_level_set": {
        "uz": "{check} Anti-reklama chegarasi: <b>{level}</b>/100",
        "ru": "{check} Порог антирекламы: <b>{level}</b>/100",
        "en": "{check} Anti-ad threshold: <b>{level}</b>/100",
    },
    "antiad_bad_grace": {
        "uz": "{cross} Muhlat 0–300 soniya bo'lishi kerak (0 = darhol o'chirish).\n"
        "Misol: <code>/antiadgrace 10</code>",
        "ru": "{cross} Отсрочка должна быть 0–300 секунд (0 = удалять сразу).\n"
        "Пример: <code>/antiadgrace 10</code>",
        "en": "{cross} Grace must be 0–300 seconds (0 = delete instantly).\n"
        "Example: <code>/antiadgrace 10</code>",
    },
    "antiad_grace_set": {
        "uz": "{check} O'zi o'chirish muhlati: <b>{sec} soniya</b>",
        "ru": "{check} Время на самостоятельное удаление: <b>{sec} сек</b>",
        "en": "{check} Self-delete grace period: <b>{sec}s</b>",
    },
    "antiad_need_reply": {
        "uz": "{cross} Bu buyruqni xabarga <b>reply</b> qilib ishlating.",
        "ru": "{cross} Используйте эту команду <b>ответом</b> на сообщение.",
        "en": "{cross} Use this command as a <b>reply</b> to a message.",
    },
    "antiad_target_admin": {
        "uz": "{cross} Admin xabarini reklama deb belgilab bo'lmaydi.",
        "ru": "{cross} Нельзя пометить сообщение админа как рекламу.",
        "en": "{cross} Can't flag an admin's message as an ad.",
    },
    "antiad_sample_short": {
        "uz": "{cross} Namuna juda qisqa (kamida {min} belgi) — model buzilmasin.",
        "ru": "{cross} Образец слишком короткий (минимум {min} символов).",
        "en": "{cross} Sample too short (at least {min} characters).",
    },
    "antiad_sample_spam": {
        "uz": "{check} Reklama namunasi saqlandi — model o'rganadi. Xabar o'chirildi.",
        "ru": "{check} Образец рекламы сохранён — модель обучается. Сообщение удалено.",
        "en": "{check} Ad sample saved — model will learn. Message removed.",
    },
    "antiad_sample_ham": {
        "uz": '{check} "Reklama emas" namunasi saqlandi — model o\'rganadi.',
        "ru": "{check} Образец «не реклама» сохранён — модель обучается.",
        "en": '{check} "Not an ad" sample saved — model will learn.',
    },
    "antiad_test": {
        "uz": "{search} <b>Anti-reklama sinovi</b>\n\n"
        "Ball: <b>{score}</b>/100 (chegara {threshold})\n"
        "Xulosa: <b>{verdict}</b>\n"
        "Sabablar: <i>{reasons}</i>",
        "ru": "{search} <b>Тест антирекламы</b>\n\n"
        "Балл: <b>{score}</b>/100 (порог {threshold})\n"
        "Вердикт: <b>{verdict}</b>\n"
        "Причины: <i>{reasons}</i>",
        "en": "{search} <b>Anti-ad test</b>\n\n"
        "Score: <b>{score}</b>/100 (threshold {threshold})\n"
        "Verdict: <b>{verdict}</b>\n"
        "Reasons: <i>{reasons}</i>",
    },
    "antiad_is_ad": {"uz": "REKLAMA", "ru": "РЕКЛАМА", "en": "AD"},
    "antiad_is_clean": {"uz": "toza", "ru": "чисто", "en": "clean"},
    "antiad_model_on": {
        "uz": "o'rgatilgan (faol)",
        "ru": "обучена (активна)",
        "en": "trained (active)",
    },
    "antiad_model_off": {
        "uz": "hali o'rgatilmagan (kamida {need_spam} reklama + {need_ham} toza namuna kerak; "
        "hozircha faqat evristika ishlaydi)",
        "ru": "ещё не обучена (нужно минимум {need_spam} рекламных + {need_ham} чистых "
        "образцов; пока работает только эвристика)",
        "en": "not trained yet (needs at least {need_spam} ad + {need_ham} clean samples; "
        "heuristics only for now)",
    },
    "antiad_stats": {
        "uz": "{shield} <b>Anti-reklama</b>\n\n"
        "Holat: <b>{state}</b>\n"
        "Chegara: <b>{level}</b>/100 · Harakat: <b>{mode}</b> · Muhlat: <b>{sec}s</b>\n"
        "Namunalar: <b>{spam}</b> reklama / <b>{ham}</b> toza\n"
        "Model: {model}",
        "ru": "{shield} <b>Антиреклама</b>\n\n"
        "Статус: <b>{state}</b>\n"
        "Порог: <b>{level}</b>/100 · Действие: <b>{mode}</b> · Отсрочка: <b>{sec}с</b>\n"
        "Образцы: <b>{spam}</b> реклама / <b>{ham}</b> чистые\n"
        "Модель: {model}",
        "en": "{shield} <b>Anti-ad</b>\n\n"
        "State: <b>{state}</b>\n"
        "Threshold: <b>{level}</b>/100 · Action: <b>{mode}</b> · Grace: <b>{sec}s</b>\n"
        "Samples: <b>{spam}</b> ad / <b>{ham}</b> clean\n"
        "Model: {model}",
    },
    # Anti-reklama inline tugmalari (faqat adminlar bosa oladi)
    "btn_ad_spam": {"uz": "Bu reklama", "ru": "Это реклама", "en": "It's an ad"},
    "btn_ad_ham": {"uz": "Reklama emas", "ru": "Не реклама", "en": "Not an ad"},
    "btn_ad_undo": {"uz": "Xato edi", "ru": "Это была ошибка", "en": "That was wrong"},
    "antiad_cb_admin_only": {
        "uz": "⛔ Bu tugmani faqat guruh adminlari bosa oladi.",
        "ru": "⛔ Эту кнопку могут нажимать только админы группы.",
        "en": "⛔ Only group admins can use this button.",
    },
    "antiad_cb_expired": {
        "uz": "⏳ Bu tugma eskirgan (bot qayta ishga tushgan). "
        "Xabarga reply qilib /spam yoki /notspam ishlating.",
        "ru": "⏳ Кнопка устарела (бот перезапускался). "
        "Ответьте на сообщение командой /spam или /notspam.",
        "en": "⏳ This button expired (the bot restarted). "
        "Reply to the message with /spam or /notspam instead.",
    },
    "antiad_cb_spam_done": {
        "uz": "Reklama o'chirildi va model o'rgandi.",
        "ru": "Реклама удалена, модель обучена.",
        "en": "Ad removed, model trained.",
    },
    "antiad_cb_ham_done": {
        "uz": '✅ Xabar joyida qoldi, jazo berilmadi. Model "bu reklama emas" deb o\'rgandi — '
        "shunga o'xshash xabarlar endi kamroq belgilanadi.",
        "ru": "✅ Сообщение осталось, наказания нет. Модель обучена: «это не реклама» — "
        "похожие сообщения будут отмечаться реже.",
        "en": '✅ Message kept, no punishment. The model learned "not an ad" — '
        "similar messages will be flagged less often.",
    },
    "antiad_cb_undo_done": {
        "uz": "↩️ {n} ta ogohlantirish bekor qilindi va model o'rgandi.\n\n"
        "Diqqat: o'chirilgan xabarni Telegram qaytarib bo'lmaydi.",
        "ru": "↩️ Отменено предупреждений: {n}. Модель обучена.\n\n"
        "Внимание: удалённое сообщение Telegram вернуть нельзя.",
        "en": "↩️ {n} warning(s) revoked, model trained.\n\n"
        "Note: Telegram can't restore a deleted message.",
    },
    "antiad_undone": {
        "uz": "{cancel} {user} — xato aniqlandi, ogohlantirish bekor qilindi.",
        "ru": "{cancel} {user} — ошибка, предупреждение отменено.",
        "en": "{cancel} {user} — false positive, warning revoked.",
    },
    "cmd_allowchannel": {
        "uz": "Kanalni oq ro'yxatga qo'shish (reklama filtridan ozod)",
        "ru": "Добавить канал в белый список (без фильтра рекламы)",
        "en": "Whitelist a channel (exempt from ad filter)",
    },
    "cmd_disallowchannel": {
        "uz": "Kanalni oq ro'yxatdan olib tashlash",
        "ru": "Удалить канал из белого списка",
        "en": "Remove a channel from the whitelist",
    },
    "cmd_allowchannels": {
        "uz": "Oq ro'yxatdagi kanallar ro'yxati",
        "ru": "Список каналов в белом списке",
        "en": "List whitelisted channels",
    },
    "cmd_antiad": {
        "uz": "Anti-reklama skaneri (yoq/o'chir)",
        "ru": "Антирекламный сканер (вкл/выкл)",
        "en": "Anti-ad scanner (on/off)",
    },
    "cmd_spam": {
        "uz": "Reply: bu — reklama (o'rgat + o'chir)",
        "ru": "Ответом: это реклама (обучить + удалить)",
        "en": "Reply: this is an ad (train + delete)",
    },
    "cmd_notspam": {
        "uz": "Reply: bu reklama emas (o'rgat)",
        "ru": "Ответом: это не реклама (обучить)",
        "en": "Reply: not an ad (train)",
    },
    "btn_antiad_on": {
        "uz": "Anti-reklama: ✅ Yoniq",
        "ru": "Антиреклама: ✅ Вкл",
        "en": "Anti-ad: ✅ ON",
    },
    "btn_antiad_off": {
        "uz": "Anti-reklama: ⚪ O'chiq",
        "ru": "Антиреклама: ⚪ Выкл",
        "en": "Anti-ad: ⚪ OFF",
    },
    # ── Join DM fallback (bot join so'rovlarga tayinlanmagan guruh) ──────────────
    "join_dm_captcha": {
        "uz": "{shield} <b>{title}</b> guruhiga kirish so'rovingiz qabul qilindi.\n\n"
        "Bot emasligingizni tasdiqlash uchun pastdagi tugmani bosing — "
        "bir necha soniya oladi.\n\n{timer} Vaqt: <b>{min} daqiqa</b>",
        "ru": "{shield} Ваша заявка в группу <b>{title}</b> получена.\n\n"
        "Нажмите кнопку ниже, чтобы подтвердить, что вы не бот — "
        "это займёт несколько секунд.\n\n{timer} Время: <b>{min} мин</b>",
        "en": "{shield} Your request to join <b>{title}</b> was received.\n\n"
        "Tap the button below to confirm you are not a bot — "
        "it takes a few seconds.\n\n{timer} Time: <b>{min} min</b>",
    },
    "btn_join_verify": {"uz": "Tekshiruvdan o'tish", "ru": "Пройти проверку", "en": "Verify"},
    # ── Rich jadval sarlavhalari (/stats, /modlog) ─────────────────────────────
    "st_metric": {"uz": "Ko'rsatkich", "ru": "Показатель", "en": "Metric"},
    "st_value": {"uz": "Qiymat", "ru": "Значение", "en": "Value"},
    "st_requests": {"uz": "Kirish so'rovlari", "ru": "Заявки на вступление", "en": "Join requests"},
    "st_opened": {"uz": "Captcha'ni ochganlar", "ru": "Открыли капчу", "en": "Opened captcha"},
    "st_approved": {"uz": "Qabul qilindi", "ru": "Принято", "en": "Approved"},
    "st_timeout": {"uz": "Vaqt tugadi", "ru": "Истекло время", "en": "Timed out"},
    "st_declined": {"uz": "Rad etildi", "ru": "Отклонено", "en": "Declined"},
    "st_queued": {"uz": "Adminlarga qoldirildi", "ru": "Оставлено админам", "en": "Left to admins"},
    "st_via_dm": {
        "uz": "Shaxsiy xabar orqali",
        "ru": "Через личные сообщения",
        "en": "Via private message",
    },
    "st_avg_slide": {
        "uz": "O'rtacha yechish (ms)",
        "ru": "Среднее решение (мс)",
        "en": "Avg solve (ms)",
    },
    "st_joins_7d": {"uz": "7 kunda kirgan", "ru": "Вступили за 7 дней", "en": "Joined in 7 days"},
    "st_ads": {
        "uz": "Anti-reklama harakatlari",
        "ru": "Действия антирекламы",
        "en": "Anti-ad actions",
    },
    "st_floods": {"uz": "Flood jazolari", "ru": "Наказания за флуд", "en": "Flood penalties"},
    "st_mod": {"uz": "Moderatsiya", "ru": "Модерация", "en": "Moderation"},
    "st_mau": {"uz": "Faol (30 kun)", "ru": "Активные (30 дней)", "en": "Active (30 days)"},
    "st_reach": {"uz": "Qamrov (30 kun)", "ru": "Охват (30 дней)", "en": "Reach (30 days)"},
    "mau_title": {
        "uz": "{stats} VectorGuard faolligi",
        "ru": "{stats} Активность VectorGuard",
        "en": "{stats} VectorGuard activity",
    },
    "mau_dau": {"uz": "DAU (bugun)", "ru": "DAU (сегодня)", "en": "DAU (today)"},
    "mau_wau": {"uz": "WAU (7 kun)", "ru": "WAU (7 дней)", "en": "WAU (7 days)"},
    "mau_mau": {"uz": "MAU (30 kun)", "ru": "MAU (30 дней)", "en": "MAU (30 days)"},
    "mau_reach": {
        "uz": "Qamrov 30 kun (guruhda ko'ringan)",
        "ru": "Охват 30 дней (видны в группах)",
        "en": "Reach 30 days (seen in groups)",
    },
    "mau_total": {
        "uz": "Jami (barcha vaqt)",
        "ru": "Всего (за всё время)",
        "en": "Total (all time)",
    },
    "mau_by_kind": {
        "uz": "Muloqot turi (30 kun)",
        "ru": "Тип взаимодействия (30 дней)",
        "en": "Interaction type (30 days)",
    },
    "mau_top_groups": {
        "uz": "Eng faol guruhlar (MAU)",
        "ru": "Самые активные группы (MAU)",
        "en": "Most active groups (MAU)",
    },
    "mau_note": {
        "uz": "Bizning hisob: bot bilan muloqot (join, captcha, buyruq, tugma, shaxsiy chat). "
        "Telegram profildagi MAU'ni faqat ~10 000 dan yuqori botlarga ko'rsatadi.",
        "ru": "Наш счётчик: взаимодействия с ботом (заявка, капча, команда, кнопка, ЛС). "
        "Telegram показывает MAU в профиле только ботам примерно от 10 000.",
        "en": "Our counter: interactions with the bot (join, captcha, command, button, DM). "
        "Telegram shows profile MAU only for bots above roughly 10,000.",
    },
    # ── Sozlama tekshiruvi (G2-B) ───────────────────────────────────────────────
    "cmd_health": {
        "uz": "Bot sozlamasini tekshirish",
        "ru": "Проверка настройки бота",
        "en": "Check bot setup",
    },
    "health_title": {
        "uz": "{gear} <b>{title}</b> — himoya holati",
        "ru": "{gear} <b>{title}</b> — состояние защиты",
        "en": "{gear} <b>{title}</b> — protection status",
    },
    "chk_admin": {
        "uz": "Bot guruhda admin",
        "ru": "Бот — администратор группы",
        "en": "Bot is a group admin",
    },
    "chk_restrict": {
        "uz": "A'zolarni cheklash huquqi (captcha, flood)",
        "ru": "Право ограничивать участников (капча, флуд)",
        "en": "Restrict members right (captcha, flood)",
    },
    "chk_delete": {
        "uz": "Xabarlarni o'chirish huquqi (reklama, filtrlar)",
        "ru": "Право удалять сообщения (реклама, фильтры)",
        "en": "Delete messages right (ads, filters)",
    },
    "chk_invite": {
        "uz": "Foydalanuvchi qo'shish huquqi (kirish so'rovlari)",
        "ru": "Право приглашать (заявки на вступление)",
        "en": "Invite users right (join requests)",
    },
    "chk_guard": {
        "uz": "Bot kirish so'rovlarini tekshiruvchi sifatida tayinlangan",
        "ru": "Бот назначен обработчиком заявок на вступление",
        "en": "Bot is assigned to process join requests",
    },
    "health_fix": {
        "uz": "Himoya to'liq ishlashi uchun guruh sozlamalarida botni admin qiling va yuqoridagi "
        "huquqlarni yoqing.",
        "ru": "Чтобы защита работала полностью, сделайте бота администратором и включите права выше.",
        "en": "For full protection, make the bot an admin and enable the rights above.",
    },
    "health_readd": {
        "uz": "Yoki kerakli huquqlar bilan qayta qo'shing: {url}",
        "ru": "Или добавьте заново с нужными правами: {url}",
        "en": "Or re-add it with the required rights: {url}",
    },
    "health_tip": {
        "uz": "Asosiy himoya ishlayapti. ⚠️ bandini bajarsangiz, captcha kirish so'rovi oynasining "
        "o'zida chiqadi.",
        "ru": "Основная защита работает. Выполните пункт ⚠️ — тогда капча откроется прямо в окне заявки.",
        "en": "Core protection works. Fix the ⚠️ item and the captcha opens right in the request window.",
    },
    "health_ok": {
        "uz": "Hammasi joyida — guruh to'liq himoyalangan.",
        "ru": "Всё в порядке — группа полностью защищена.",
        "en": "All good — the group is fully protected.",
    },
    "setup_reminder": {
        "uz": "{warning} Eslatma: botning <b>{title}</b> guruhidagi sozlamasi hali to'liq emas — "
        "shu sababli guruh himoyasiz qolishi mumkin.",
        "ru": "{warning} Напоминание: бот в группе <b>{title}</b> настроен не полностью — "
        "группа может остаться без защиты.",
        "en": "{warning} Reminder: the bot isn't fully set up in <b>{title}</b> — the group may be "
        "left unprotected.",
    },
    # ── Guruh ichidagi captcha (G2-A) ───────────────────────────────────────────
    "oc_challenge": {
        "uz": "{shield} {user}, guruhga xush kelibsiz! Bot emasligingizni tasdiqlang:\n\n"
        "<b>{q} = ?</b>\n\n{timer} {min} daqiqa ichida to'g'ri javobni bosing.",
        "ru": "{shield} {user}, добро пожаловать! Подтвердите, что вы не бот:\n\n"
        "<b>{q} = ?</b>\n\n{timer} Нажмите правильный ответ в течение {min} мин.",
        "en": "{shield} {user}, welcome! Please confirm you are not a bot:\n\n"
        "<b>{q} = ?</b>\n\n{timer} Tap the correct answer within {min} min.",
    },
    "oc_not_you": {
        "uz": "Bu tekshiruv siz uchun emas.",
        "ru": "Эта проверка не для вас.",
        "en": "This check isn't for you.",
    },
    "oc_expired": {
        "uz": "Bu tekshiruv tugagan.",
        "ru": "Эта проверка уже завершена.",
        "en": "This check has ended.",
    },
    "oc_passed": {
        "uz": "Tasdiqlandi — endi yozishingiz mumkin.",
        "ru": "Подтверждено — теперь вы можете писать.",
        "en": "Verified — you can now send messages.",
    },
    "oc_wrong": {
        "uz": "Noto'g'ri javob. Yangi savol berildi ({left} ta urinish qoldi).",
        "ru": "Неверно. Задан новый вопрос (осталось попыток: {left}).",
        "en": "Wrong answer. A new question was set ({left} attempts left).",
    },
    "oc_failed": {
        "uz": "Urinishlar tugadi.",
        "ru": "Попытки закончились.",
        "en": "No attempts left.",
    },
    # ── Guest mode: "Bu reklamami?" (G6) ────────────────────────────────────────
    "guest_title": {"uz": "Bu reklamami?", "ru": "Это реклама?", "en": "Is this an ad?"},
    "guest_usage": {
        "uz": "{search} Xabarga <b>reply</b> qilib meni chaqiring — u reklamami yoki yo'qligini baholayman.",
        "ru": "{search} Ответьте на сообщение и упомяните меня — я оценю, реклама ли это.",
        "en": "{search} Reply to a message and mention me — I'll rate whether it's an ad.",
    },
    "guest_ad_yes": {
        "uz": "{warning} <b>Ehtimol reklama</b> — ball {score}/100\nSignallar: {reasons}",
        "ru": "{warning} <b>Вероятно, реклама</b> — балл {score}/100\nПризнаки: {reasons}",
        "en": "{warning} <b>Likely an ad</b> — score {score}/100\nSignals: {reasons}",
    },
    "guest_ad_no": {
        "uz": "{check} <b>Reklamaga o'xshamaydi</b> — ball {score}/100\nSignallar: {reasons}",
        "ru": "{check} <b>Не похоже на рекламу</b> — балл {score}/100\nПризнаки: {reasons}",
        "en": "{check} <b>Doesn't look like an ad</b> — score {score}/100\nSignals: {reasons}",
    },
    "guest_disclaimer": {
        "uz": "<i>Taxminiy baho. VectorGuard guruhingizda bo'lsa, bunday xabarlarni o'zi tozalaydi.</i>",
        "ru": "<i>Оценка приблизительная. В вашей группе VectorGuard удаляет такие сообщения сам.</i>",
        "en": "<i>An estimate. In your group, VectorGuard removes such messages automatically.</i>",
    },
    "btn_guest_protect": {
        "uz": "Guruhimni himoyalash",
        "ru": "Защитить мою группу",
        "en": "Protect my group",
    },
    # ── Brending (G4-2) ─────────────────────────────────────────────────────────
    "branding": {
        "uz": '<i>🛡 @{bot} himoyasida · <a href="{url}">guruhingizga qo\'shing</a></i>',
        "ru": '<i>🛡 Под защитой @{bot} · <a href="{url}">добавить в свою группу</a></i>',
        "en": '<i>🛡 Protected by @{bot} · <a href="{url}">add to your group</a></i>',
    },
    "cmd_branding": {
        "uz": '"Himoyasida" yozuvi (Premium)',
        "ru": "Подпись «Под защитой» (Premium)",
        "en": '"Protected by" footer (Premium)',
    },
    "branding_premium_only": {
        "uz": "{star} Yozuvni o'chirish faqat Premium tarifda mumkin: /upgrade",
        "ru": "{star} Отключить подпись можно только на тарифе Premium: /upgrade",
        "en": "{star} Removing the footer requires Premium: /upgrade",
    },
    "branding_state": {
        "uz": '{check} "Himoyasida" yozuvi: <b>{state}</b>',
        "ru": "{check} Подпись «Под защитой»: <b>{state}</b>",
        "en": '{check} "Protected by" footer: <b>{state}</b>',
    },
    # ── Referal (G4b) ───────────────────────────────────────────────────────────
    "cmd_referral": {
        "uz": "Referal havolam",
        "ru": "Моя реферальная ссылка",
        "en": "My referral link",
    },
    "referral_info": {
        "uz": "{star} <b>Referal havolangiz</b>\n\n<code>{link}</code>\n\n"
        "Shu havola orqali qo'shilgan <b>yangi</b> guruh (kamida {min} a'zo) {days} kun faol "
        "qolsa, sizga <b>+{reward} kun Premium</b> beriladi.\n\n"
        "Tavsiya qilingan guruhlar: <b>{total}</b> · mukofotlangan: <b>{rewarded}</b>",
        "ru": "{star} <b>Ваша реферальная ссылка</b>\n\n<code>{link}</code>\n\n"
        "Если <b>новая</b> группа (от {min} участников), добавленная по ссылке, будет активна "
        "{days} дней — вы получите <b>+{reward} дней Premium</b>.\n\n"
        "Приглашено групп: <b>{total}</b> · вознаграждено: <b>{rewarded}</b>",
        "en": "{star} <b>Your referral link</b>\n\n<code>{link}</code>\n\n"
        "When a <b>new</b> group (at least {min} members) added via this link stays active for "
        "{days} days, you get <b>+{reward} days of Premium</b>.\n\n"
        "Referred groups: <b>{total}</b> · rewarded: <b>{rewarded}</b>",
    },
    "btn_referral_share": {"uz": "Ulashish", "ru": "Поделиться", "en": "Share"},
    "referral_share_text": {
        "uz": "Guruhingizni spam, reklama va botlardan VectorGuard himoya qiladi:",
        "ru": "VectorGuard защищает группу от спама, рекламы и ботов:",
        "en": "VectorGuard protects your group from spam, ads and bots:",
    },
    "referral_reward_applied": {
        "uz": "{party} Rahmat! Siz tavsiya qilgan <b>{title}</b> guruhi {days} kun faol qoldi — "
        "guruhlaringizga <b>+{reward} kun Premium</b> qo'shildi.",
        "ru": "{party} Спасибо! Группа <b>{title}</b>, которую вы порекомендовали, активна {days} "
        "дней — вашим группам добавлено <b>+{reward} дней Premium</b>.",
        "en": "{party} Thank you! <b>{title}</b>, the group you referred, stayed active for {days} "
        "days — <b>+{reward} days of Premium</b> were added to your groups.",
    },
    "referral_reward_saved": {
        "uz": "{party} Rahmat! Siz tavsiya qilgan <b>{title}</b> guruhi {days} kun faol qoldi. "
        "<b>+{reward} kun Premium</b> saqlandi — botni o'z guruhingizga qo'shganingizda qo'llanadi.",
        "ru": "{party} Спасибо! Группа <b>{title}</b> активна {days} дней. <b>+{reward} дней Premium</b> "
        "сохранены — они применятся, когда вы добавите бота в свою группу.",
        "en": "{party} Thank you! <b>{title}</b> stayed active for {days} days. <b>+{reward} days of "
        "Premium</b> are saved and will apply when you add the bot to your group.",
    },
    "mau_cohorts": {
        "uz": "Guruhlar manba bo'yicha (begona)",
        "ru": "Группы по источнику (внешние)",
        "en": "Groups by source (external)",
    },
    "mau_cohort_head": {
        "uz": "Manba|Qo'shilgan|Bor|14k+|Ushlangan",
        "ru": "Источник|Добавлено|Есть|14д+|Удержано",
        "en": "Source|Added|Present|14d+|Retained",
    },
    "ml_time": {"uz": "Vaqt", "ru": "Время", "en": "Time"},
    "ml_action": {"uz": "Harakat", "ru": "Действие", "en": "Action"},
    "ml_target": {"uz": "Kimga", "ru": "Кому", "en": "Target"},
    "ml_reason": {"uz": "Sabab", "ru": "Причина", "en": "Reason"},
    "guard_missing_owner": {
        "uz": "{warning} <b>{title}</b>: @{bot} guruhda join so'rovlarni tekshiruvchi sifatida "
        "tayinlanmagan.\n\nShuning uchun yangi a'zolarga captcha shaxsiy xabar orqali "
        "yuborilyapti — shaxsiy xabarlari yopiq bo'lganlar uni ko'rmaydi va ularning "
        "so'rovi adminlarga qoladi.\n\nGuruh sozlamalarida a'zolik so'rovlarini qayta "
        "ishlash uchun @{bot} ni tanlang — shunda captcha so'rov oynasining o'zida chiqadi.",
        "ru": "{warning} <b>{title}</b>: @{bot} не назначен обработчиком заявок на вступление.\n\n"
        "Поэтому капча отправляется новым участникам в личные сообщения — те, у кого "
        "ЛС закрыты, её не увидят, и их заявка останется администраторам.\n\n"
        "В настройках группы выберите @{bot} для обработки заявок — тогда капча "
        "откроется прямо в окне заявки.",
        "en": "{warning} <b>{title}</b>: @{bot} is not assigned to process join requests.\n\n"
        "So the captcha is sent to new members by private message — those with closed "
        "DMs won't see it and their request is left to the admins.\n\n"
        "In the group settings, choose @{bot} to process join requests — the captcha "
        "will then open right in the request window.",
    },
}


def normalize_lang(language_code: str | None) -> str:
    """'ru', 'en-US', 'uz-UZ' → qo'llab-quvvatlanadigan til kodi."""
    if not language_code:
        return DEFAULT_LANG
    base = language_code.split("-", 1)[0].lower()
    return base if base in SUPPORTED else DEFAULT_LANG


def t(key: str, language_code: str | None = None, **kwargs: object) -> str:
    from vectorguard.shared.emoji import emoji_map

    lang = normalize_lang(language_code)
    table = _MESSAGES.get(key, {})
    template = table.get(lang) or table.get(DEFAULT_LANG) or key
    # emoji placeholderlar + chaqiruvchi kwargs (kwargs ustun)
    fmt = {**emoji_map(), **kwargs}
    try:
        return template.format(**fmt)
    except KeyError, IndexError:
        return template
