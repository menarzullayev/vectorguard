"""Sentry sends no token, init data, message text or user name (0007 monitoring).

The test uses the real sentry_sdk.init with a fake transport; the secrets are built at run time,
so no literal secret is in the test source either.
"""

import logging
from collections.abc import Iterator

import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

from tests.sentry_raiser import raise_with_locals
from vectorguard.shared.infrastructure.monitoring import errors


def _secrets() -> dict[str, str]:
    return {
        "token": "".join(["987654321", ":", "AA", "Fake-", "bot-", "token-", "x" * 20]),
        "name": "".join(["Anna-", "Svetlova"]),
        "init_data": "".join(["query_id=AAH&user=%7B%22id%22%3A", "42", "%7D&hash=ab"]),
        "text": "".join(["private message ", "about ", "the price"]),
    }


class _Transport(Transport):
    """Minimal transport: records serialized envelopes instead of sending them."""

    def __init__(self) -> None:
        super().__init__()
        self.envelopes: list[str] = []

    def capture_envelope(self, envelope: object) -> None:
        serialize = envelope.serialize
        self.envelopes.append(serialize().decode("utf-8", "replace"))

    def flush(self, timeout: float, callback: object = None) -> None:
        return None

    def kill(self) -> None:
        return None


@pytest.fixture
def transport() -> Iterator[_Transport]:
    fake = _Transport()
    errors.init_sentry("https://public@example.invalid/1", transport=fake)
    yield fake
    sentry_sdk.init()  # no DSN: back to the no-op client for other tests


def test_handled_exception_sends_no_secret_and_no_locals(transport: _Transport) -> None:
    s = _secrets()
    try:
        raise_with_locals(s["token"], s["name"], s["init_data"], s["text"])
    except RuntimeError:
        sentry_sdk.capture_exception()
    sentry_sdk.flush()
    assert transport.envelopes, "an event should have been sent"
    sent = "\n".join(transport.envelopes)
    for value in s.values():
        assert value not in sent
    assert '"vars"' not in sent
    assert "raise_with_locals" in sent  # the source frame itself is allowed


def test_log_error_keeps_only_the_template(transport: _Transport) -> None:
    s = _secrets()
    logging.getLogger("vectorguard.test").error(
        "sent %s to %s, token %s", s["text"], s["name"], s["token"]
    )
    sentry_sdk.flush()
    sent = "\n".join(transport.envelopes)
    for value in s.values():
        assert value not in sent
    assert "sent %s to %s, token %s" in sent  # the template is what is sent


def test_token_in_an_exception_message_is_redacted(transport: _Transport) -> None:
    s = _secrets()
    try:
        raise RuntimeError(f"telegram said: https://api.example.invalid/bot{s['token']}/getMe")
    except RuntimeError:
        sentry_sdk.capture_exception()
    sentry_sdk.flush()
    sent = "\n".join(transport.envelopes)
    assert s["token"] not in sent
    assert "[redacted-token]" in sent


def test_healthchecks_url_is_redacted(transport: _Transport) -> None:
    key = "".join(["hc-key-", "0123456789"])
    try:
        raise RuntimeError("ping failed: https://hc-ping.com/" + key + "/vectorguard-api")
    except RuntimeError:
        sentry_sdk.capture_exception()
    sentry_sdk.flush()
    sent = "\n".join(transport.envelopes)
    assert key not in sent
    assert "[redacted-url]" in sent


def test_no_dsn_starts_nothing() -> None:
    assert errors.init_sentry("") is False


def test_logged_exception_is_one_event_with_its_type_and_no_values(transport: _Transport) -> None:
    s = _secrets()
    logger = logging.getLogger("vectorguard.test")
    try:
        raise_with_locals(s["token"], s["name"], s["init_data"], s["text"])
    except RuntimeError:
        logger.exception("handler failed")
    sentry_sdk.flush()
    assert len(transport.envelopes) == 1
    sent = transport.envelopes[0]
    assert "RuntimeError" in sent
    for value in s.values():
        assert value not in sent
