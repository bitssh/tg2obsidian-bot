from collections.abc import AsyncIterator

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest

from tg2obsidian_bot.domain import FileTooBigError

_DOWNLOAD_TIMEOUT_SECONDS = 300


class TelegramFiles:
    """FileSource that streams files from the Bot API, so the bot never keeps them in memory or on disk."""

    def __init__(self, bot: Bot) -> None:
        self._bot = bot

    async def open(self, file_id: str) -> AsyncIterator[bytes]:
        try:
            file = await self._bot.get_file(file_id)
        except TelegramBadRequest as error:
            if "too big" in error.message:
                raise FileTooBigError(file_id) from error
            raise
        if file.file_path is None:
            raise FileTooBigError(file_id)
        url = self._bot.session.api.file_url(self._bot.token, file.file_path)
        return self._bot.session.stream_content(url, timeout=_DOWNLOAD_TIMEOUT_SECONDS)
