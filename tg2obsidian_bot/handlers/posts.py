from datetime import UTC, datetime, timedelta

from aiogram import F, Router
from aiogram.types import Message, ReactionTypeEmoji

from tg2obsidian_bot.domain import DOWNLOAD_LIMIT, AlbumItem, Inbox, TokenRepository
from tg2obsidian_bot.telegram_post import post_from_message

router = Router(name="posts")
router.message.filter(F.chat.type == "private")

# Keeps a public bot's database bounded when nobody fetches the posts.
MAX_PENDING_POSTS = 1000

# Telegram delivers an album's items within a second or so; the plugin gets the album after this quiet time.
ALBUM_SETTLE_TIME = timedelta(seconds=3)

_SAVED = [ReactionTypeEmoji(emoji="👌")]


@router.message(F.text | F.caption | F.rich_message | F.photo | F.video | F.animation | F.video_note)
async def handle_post(message: Message, inbox: Inbox, tokens: TokenRepository) -> None:
    pending = await inbox.count_posts(message.chat.id)
    if pending >= MAX_PENDING_POSTS:
        await message.reply(
            f"Your inbox already holds {MAX_PENDING_POSTS} posts. Let the Obsidian plugin fetch them first."
        )
        return

    post = post_from_message(message)
    if message.media_group_id:
        item = AlbumItem(album_id=message.media_group_id, position=message.message_id, post=post)
        await inbox.add_album_item(message.chat.id, item, ready_at=datetime.now(UTC) + ALBUM_SETTLE_TIME)
    else:
        await inbox.add_post(message.chat.id, post)
    # A reaction instead of a reply keeps the chat clean when forwarding many posts at once.
    await message.react(_SAVED)
    if any(media.size and media.size > DOWNLOAD_LIMIT for media in post.media):
        await message.reply(
            "Saved, but Telegram doesn't let bots download files over 20 MB. "
            "The note will show a preview and link to the original post instead of the video."
        )
    # Hint once per batch, not on every forwarded post.
    if pending == 0 and not await tokens.has_token(message.chat.id):
        await message.answer("Saved. Send /connect to link the Obsidian plugin that fetches your posts.")


@router.message()
async def handle_unsupported(message: Message) -> None:
    # Albums can mix in documents or audio, which aren't supported; one complaint per album is enough.
    if message.media_group_id is None:
        await message.answer("Send or forward me a post with text, photos or videos.")
