"""Sentry setup that sends no personal or secret data (0007 monitoring).

Tokens appear in URLs, error texts and log arguments; user names and message texts appear in
local variables. So: no user info, no local variables, no HTTP bodies, no cookies, no query
strings, no breadcrumbs, log messages only as templates, and a last-line scrub of every string.
Source lines of the failing frames are still sent (they are code, not data).
"""

from __future__ import annotations

import logging
import re
from typing import Any, cast

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration
from sentry_sdk.types import DataCollectionUserOptions, Event, Hint

# A Telegram bot token: <numeric id>:<secret>.
_TOKEN = re.compile(r"\d{6,}:[A-Za-z0-9_-]{30,}")
# A Healthchecks ping URL carries the check key.
_HC_URL = re.compile(r"https?://hc-ping\.com/[^\s\"']*")

DATA_COLLECTION: DataCollectionUserOptions = cast(
    DataCollectionUserOptions,
    {
        "user_info": False,
        "stack_frame_variables": False,
        "http_bodies": [],
        "cookies": {"mode": "off"},
        "url_query_params": {"mode": "off"},
        "database_query_data": False,
        "queues": False,
    },
)


def redact(text: str) -> str:
    return _HC_URL.sub("[redacted-url]", _TOKEN.sub("[redacted-token]", text))


def _redact_tree(node: Any) -> Any:
    if isinstance(node, str):
        return redact(node)
    if isinstance(node, dict):
        return {key: _redact_tree(value) for key, value in node.items()}
    if isinstance(node, list):
        return [_redact_tree(value) for value in node]
    return node


def scrub(event: Event, hint: Hint) -> Event | None:
    """before_send: keep the log template only, drop locals and request data, redact strings."""
    data: dict[str, Any] = cast("dict[str, Any]", event)
    data.pop("extra", None)
    data.pop("request", None)
    data.pop("user", None)
    data.pop("breadcrumbs", None)
    logentry = data.get("logentry")
    if isinstance(logentry, dict):
        data["logentry"] = {"message": logentry.get("message")}
    for value in (data.get("exception") or {}).get("values") or []:
        for frame in (value.get("stacktrace") or {}).get("frames") or []:
            frame.pop("vars", None)
    return cast(Event, _redact_tree(data))


def init_sentry(dsn: str, transport: Any | None = None) -> bool:
    """Starts Sentry when a DSN is given; returns whether it did. `transport` is for tests only."""
    if not dsn:
        return False
    sentry_sdk.init(
        dsn=dsn,
        transport=transport,
        data_collection=DATA_COLLECTION,
        max_breadcrumbs=0,
        auto_enabling_integrations=False,
        integrations=[LoggingIntegration(level=None, event_level=logging.ERROR)],
        before_send=scrub,
        traces_sample_rate=0.0,
    )
    return True
