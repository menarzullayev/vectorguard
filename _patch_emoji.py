# -*- coding: utf-8 -*-
"""Emoji consistency pass: 2 yangi slot + xabar matnidagi emoji -> {placeholder}
+ 3 tugmaga custom-emoji ikonka (label'dan oddiy emoji olib tashlanadi)."""
import sys, pathlib

def rep(path, old, new, n=1):
    p = pathlib.Path(path)
    s = p.read_text(encoding="utf-8")
    c = s.count(old)
    if c != n:
        print(f"!! {path}: '{old[:40]}...' count={c} (kutilgan {n})")
        sys.exit(2)
    p.write_text(s.replace(old, new), encoding="utf-8")
    print(f"ok ({c}) {old[:38]}")

EM = "src/vectorguard/bot/emoji.py"
I = "src/vectorguard/i18n/__init__.py"
KB = "src/vectorguard/bot/keyboards.py"

# 1) emoji.py: tag + eye slotlari (DEFAULT_SLOTS boshiga)
rep(EM,
    "DEFAULT_SLOTS: dict[str, tuple[str, str]] = {\n",
    "DEFAULT_SLOTS: dict[str, tuple[str, str]] = {\n"
    '    "tag":       ("5296348778012361146", "\U0001f3f7"),\n'
    '    "eye":       ("5253959125838090076", "\U0001f441"),\n')

# 2) i18n: tugma label'laridan oddiy emoji olib tashlash (ikonka keyboards.py'da) — to'liq dict
rep(I,
    '"btn_vtag": {"uz": "\U0001f3f7 Tasdiq tegi", "ru": "\U0001f3f7 Метка", "en": "\U0001f3f7 Verified tag"}',
    '"btn_vtag": {"uz": "Tasdiq tegi", "ru": "Метка", "en": "Verified tag"}')
rep(I,
    '"btn_welcome_preview": {"uz": "\U0001f441 Ko\'rish", "ru": "\U0001f441 Просмотр", "en": "\U0001f441 Preview"}',
    '"btn_welcome_preview": {"uz": "Ko\'rish", "ru": "Просмотр", "en": "Preview"}')
rep(I,
    '"btn_live_widget": {"uz": "\U0001f4ca Jonli widget", "ru": "\U0001f4ca Живой виджет", "en": "\U0001f4ca Live widget"}',
    '"btn_live_widget": {"uz": "Jonli widget", "ru": "Живой виджет", "en": "Live widget"}')

# 3) i18n: XABAR matnidagi emoji -> custom {placeholder}
# vtag_prompt (3 til) 🏷 -> {tag}
rep(I, '"uz": "\U0001f3f7 Tasdiqlangan a\'zolar uchun teg', '"uz": "{tag} Tasdiqlangan a\'zolar uchun teg')
rep(I, '"ru": "\U0001f3f7 Отправьте метку', '"ru": "{tag} Отправьте метку')
rep(I, '"en": "\U0001f3f7 Send a tag for verified', '"en": "{tag} Send a tag for verified')
# vtag_saved (3 til)
rep(I, '"uz": "\U0001f3f7 Teg o\'rnatildi', '"uz": "{tag} Teg o\'rnatildi')
rep(I, '"ru": "\U0001f3f7 Метка задана', '"ru": "{tag} Метка задана')
rep(I, '"en": "\U0001f3f7 Tag set', '"en": "{tag} Tag set')
# vtag_cleared (3 til)
rep(I, '"uz": "\U0001f3f7 Teg o\'chirildi."', '"uz": "{tag} Teg o\'chirildi."')
rep(I, '"ru": "\U0001f3f7 Метка удалена."', '"ru": "{tag} Метка удалена."')
rep(I, '"en": "\U0001f3f7 Tag cleared."', '"en": "{tag} Tag cleared."')
# welcome_preview_header (3 til) 👁 -> {eye}
rep(I, '"uz": "\U0001f441 <b>Welcome', '"uz": "{eye} <b>Welcome')
rep(I, '"ru": "\U0001f441 <b>Так', '"ru": "{eye} <b>Так')
rep(I, '"en": "\U0001f441 <b>Welcome preview', '"en": "{eye} <b>Welcome preview')
# wiz_step_preset uz: 🔓🛡🔒 -> {unlock}{shield}{lock}
rep(I, '\U0001f513 Yumshoq · \U0001f6e1 O\'rta · \U0001f512 Qattiq',
       '{unlock} Yumshoq · {shield} O\'rta · {lock} Qattiq')
# wiz_done (3 til) ✅ -> {check}
rep(I, '"uz": "✅ <b>Tayyor!</b>', '"uz": "{check} <b>Tayyor!</b>')
rep(I, '"ru": "✅ <b>Готово!</b>', '"ru": "{check} <b>Готово!</b>')
rep(I, '"en": "✅ <b>Done!</b>', '"en": "{check} <b>Done!</b>')

# 4) keyboards.py: 3 tugmaga icon_custom_emoji_id
rep(KB,
    '                    text=t("btn_vtag", language_code),\n'
    '                    callback_data=f"p:vtag:{group_id}",\n'
    '                ),',
    '                    text=t("btn_vtag", language_code),\n'
    '                    callback_data=f"p:vtag:{group_id}",\n'
    '                    icon_custom_emoji_id=_icon("tag"),\n'
    '                ),')
rep(KB,
    '                    text=t("btn_welcome_preview", language_code),\n'
    '                    callback_data=f"wp:{group_id}",\n'
    '                ),',
    '                    text=t("btn_welcome_preview", language_code),\n'
    '                    callback_data=f"wp:{group_id}",\n'
    '                    icon_custom_emoji_id=_icon("eye"),\n'
    '                ),')
rep(KB,
    '                    text=t("btn_live_widget", language_code),\n'
    '                    callback_data=f"p:widget:{group_id}",\n'
    '                )',
    '                    text=t("btn_live_widget", language_code),\n'
    '                    callback_data=f"p:widget:{group_id}",\n'
    '                    icon_custom_emoji_id=_icon("stats"),\n'
    '                )')

print("EMOJI PASS DONE")
