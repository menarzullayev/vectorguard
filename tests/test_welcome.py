"""Welcome media yuborish (send_welcome) — media turi bo'yicha to'g'ri metod."""

from unittest.mock import AsyncMock

from tests.conftest import TEST_BOT_ID
from vectorguard.modules.verification.application.verification import send_welcome

GID = -1009900


async def test_send_welcome_photo(mock_bot: AsyncMock):
    mock_bot.send_photo = AsyncMock()
    await send_welcome(TEST_BOT_ID, GID, "salom", media_id="fid", media_type="photo")
    mock_bot.send_photo.assert_awaited_once()
    assert mock_bot.send_photo.await_args.kwargs["caption"] == "salom"


async def test_send_welcome_video(mock_bot: AsyncMock):
    mock_bot.send_video = AsyncMock()
    await send_welcome(TEST_BOT_ID, GID, None, media_id="v", media_type="video")
    mock_bot.send_video.assert_awaited_once()


async def test_send_welcome_animation(mock_bot: AsyncMock):
    mock_bot.send_animation = AsyncMock()
    await send_welcome(TEST_BOT_ID, GID, "gif", media_id="a", media_type="animation")
    mock_bot.send_animation.assert_awaited_once()


async def test_send_welcome_text_only(mock_bot: AsyncMock):
    await send_welcome(TEST_BOT_ID, GID, "matn")  # media yo'q → oddiy matn
    mock_bot.send_message.assert_awaited_once()


async def test_send_welcome_caption_truncated(mock_bot: AsyncMock):
    mock_bot.send_photo = AsyncMock()
    long = "x" * 2000
    await send_welcome(TEST_BOT_ID, GID, long, media_id="fid", media_type="photo")
    caption = mock_bot.send_photo.await_args.kwargs["caption"]
    assert len(caption) == 1024  # media caption Telegram limitiga qisqartirildi
