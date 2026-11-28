from aiogram import F, Router
from aiogram.types import Message, ReactionTypeEmoji

from tg2obsidian_bot.domain import Inbox, TokenRepository
from tg2obsidian_bot.telegram_post import post_from_message

router = Router(name="posts")
router.message.filter(F.chat.type == "private")

# Keeps a public bot's database bounded when nobody fetches the posts.
MAX_PENDING_POSTS = 1000

_SAVED = [ReactionTypeEmoji(emoji="👌")]


@router.message(F.text | F.caption)
async def handle_post(message: Message, inbox: Inbox, tokens: TokenRepository) -> None:
    pending = await inbox.count_posts(message.chat.id)
    if pending >= MAX_PENDING_POSTS:
        await message.reply(
            f"Your inbox already holds {MAX_PENDING_POSTS} posts. Let the Obsidian plugin fetch them first."
        )
        return

    await inbox.add_post(message.chat.id, post_from_message(message))
    # A reaction instead of a reply keeps the chat clean when forwarding many posts at once.
    await message.react(_SAVED)
    # Hint once per batch, not on every forwarded post.
    if pending == 0 and not await tokens.has_token(message.chat.id):
        await message.answer("Saved. Send /connect to link the Obsidian plugin that fetches your posts.")


@router.message()
async def handle_unsupported(message: Message) -> None:
    # Album items without a caption land here too; only the captioned item carries the post text.
    if message.media_group_id is None:
        await message.answer("Send or forward me a post with text.")
