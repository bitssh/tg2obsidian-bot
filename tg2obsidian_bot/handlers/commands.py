from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import BotCommand, Message
from aiogram.utils.formatting import Code, Text, as_key_value, as_list

from tg2obsidian_bot.domain import TokenRepository
from tg2obsidian_bot.tokens import hash_token, new_token

router = Router(name="commands")
router.message.filter(F.chat.type == "private")

BOT_COMMANDS = [
    BotCommand(command="connect", description="Get a token for the Obsidian plugin"),
    BotCommand(command="help", description="How to use the bot"),
]

HELP_TEXT = (
    "Forward me Telegram posts and they appear as notes in your Obsidian vault, "
    "with a short AI title, tags and the link to the original post.\n\n"
    "1. Install the Telegram Post Inbox plugin in Obsidian.\n"
    "2. Send /connect and paste the server URL and token into the plugin settings.\n"
    "3. Forward posts here. The plugin fetches them, writes the title and picks tags "
    "from the tag list in its settings."
)


@router.message(CommandStart())
@router.message(Command("help"))
async def show_help(message: Message) -> None:
    await message.answer(HELP_TEXT)


@router.message(Command("connect"))
async def connect(message: Message, tokens: TokenRepository, api_public_url: str | None) -> None:
    token = new_token()
    await tokens.set_token_hash(message.chat.id, hash_token(token))
    content = as_list(
        Text("Paste this into the Telegram Post Inbox plugin settings. It replaces your previous token."),
        *([as_key_value("Server URL", Code(api_public_url))] if api_public_url else []),
        as_key_value("Access token", Code(token)),
    )
    await message.answer(**content.as_kwargs())


# Typed (not forwarded) "/..." messages are command attempts, e.g. the removed /settags; don't store them as posts.
@router.message(F.text.startswith("/"), F.forward_origin.is_(None))
async def unknown_command(message: Message) -> None:
    await message.answer("Unknown command. Tags are now set in the Obsidian plugin settings. See /help.")
