"""Security response headers middleware (audit C13 clickjacking / C14 CSP / C15 headers).

Pure-ASGI: har HTTP javobga xavfsizlik header'larini qo'shadi. Agar handler o'zi
shu header'ni qo'ygan bo'lsa — ustidan yozmaydi (idempotent).

CSP eslatma: bu ichki admin Mini App. Telegram WebApp skripti (`telegram.org`) va
inline skript/stil ishlatiladi, shuning uchun `script-src`/`style-src`da `'unsafe-inline'`
qoldirildi (nonce-strict emas — jonli tizimda sinmaslik uchun amaliy tanlov).
`frame-ancestors` esa freymlashni faqat Telegram mijozlari bilan cheklaydi (clickjacking).
"""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Telegram Mini App faqat `telegram.org/js/telegram-web-app.js` ni yuklaydi; qolgani inline.
_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://telegram.org; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "form-action 'self'; "
    "frame-ancestors 'self' https://telegram.org https://web.telegram.org https://*.telegram.org"
)

# X-Frame-Options ATAYLAB qo'yilmaydi: u faqat 'self'/'deny' ni biladi, "telegram.org'ga
# ruxsat ber" ni ifodalay olmaydi va Telegram WebView'da Mini App'ni bloklab qo'yishi mumkin.
# Clickjacking himoyasi CSP `frame-ancestors` orqali (yuqorida).
_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"content-security-policy", _CSP.encode()),
    (b"strict-transport-security", b"max-age=63072000; includeSubDomains"),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
)


class SecurityHeadersMiddleware:
    """Har HTTP javobga xavfsizlik header'larini qo'shadigan ASGI middleware."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                existing = {k.lower() for k, _ in headers}
                for key, value in _HEADERS:
                    if key not in existing:
                        headers.append((key, value))
            await send(message)

        await self.app(scope, receive, send_wrapper)
