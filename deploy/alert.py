"""Watchdog uchun alert yuboruvchi (audit G04/G07) — root adminga Telegram DM.

Ishlatish:  uv run python deploy/alert.py "<matn>"   (deploy/watchdog.sh chaqiradi).
Throttle watchdog tomonida (stamp fayl). Xato bo'lsa jim chiqadi — watchdog'ni yiqitmaydi.
aiogram orqali yuboradi (Kerio SSL bilan ishlaydigan yagona yo'l — xom curl emas).
"""

from __future__ import annotations

import asyncio
import sys


async def main() -> None:
    text = sys.argv[1] if len(sys.argv) > 1 else "VectorGuard alert"
    try:
        from aiogram import Bot

        from vectorguard.config import settings

        admins = sorted(settings.root_admins)
        if not admins or not settings.bot_tokens:
            return
        bot = Bot(settings.bot_tokens[0])
        try:
            await bot.send_message(admins[0], f"⚠️ VectorGuard (watchdog)\n{text}"[:4000])
        finally:
            await bot.session.close()
    except Exception:
        pass


if __name__ == "__main__":
    asyncio.run(main())
