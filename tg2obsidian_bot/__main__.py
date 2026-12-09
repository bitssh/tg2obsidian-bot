import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiohttp import web
from dotenv import load_dotenv

from tg2obsidian_bot.api import create_api
from tg2obsidian_bot.config import Settings
from tg2obsidian_bot.handlers import commands, posts
from tg2obsidian_bot.storage import SqliteStorage
from tg2obsidian_bot.telegram_files import TelegramFiles


async def main() -> None:
    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    settings = Settings.from_env()

    async with SqliteStorage(settings.database_path) as storage:
        dispatcher = Dispatcher(inbox=storage, tokens=storage, api_public_url=settings.api_public_url)
        dispatcher.include_routers(commands.router, posts.router)

        async with Bot(settings.bot_token) as bot:
            runner = web.AppRunner(create_api(inbox=storage, tokens=storage, files=TelegramFiles(bot)))
            await runner.setup()
            try:
                await web.TCPSite(runner, settings.api_host, settings.api_port).start()
                await bot.set_my_commands(commands.BOT_COMMANDS)
                await dispatcher.start_polling(bot)
            finally:
                await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
