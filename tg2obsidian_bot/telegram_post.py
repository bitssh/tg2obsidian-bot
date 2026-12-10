from aiogram.types import (
    Chat,
    Message,
    MessageOrigin,
    MessageOriginChannel,
    MessageOriginChat,
    MessageOriginHiddenUser,
    MessageOriginUser,
)

from tg2obsidian_bot.domain import Media, Post
from tg2obsidian_bot.markdown import obsidian_markdown
from tg2obsidian_bot.rich_markdown import rich_message_to_markdown
from tg2obsidian_bot.telegram_media import photo_media, video_media


def post_from_message(message: Message) -> Post:
    if message.rich_message is not None:
        rich = rich_message_to_markdown(message.rich_message)
        text, media = rich.text, tuple(rich.media)
    else:
        text, media = _text(message), _media(message)

    origin = message.forward_origin
    return Post(
        text=text,
        source_url=_source_url(origin),
        source_name=_source_name(origin),
        published_at=origin.date if origin else message.date,
        media=media,
    )


def _text(message: Message) -> str:
    if message.text is not None:
        return obsidian_markdown.unparse(message.text, message.entities)
    return obsidian_markdown.unparse(message.caption or "", message.caption_entities)


def _media(message: Message) -> tuple[Media, ...]:
    if message.photo:
        return (photo_media(message.photo),)
    if message.video:
        return (video_media("video", message.video),)
    if message.animation:
        return (video_media("animation", message.animation),)
    if message.video_note:
        return (video_media("video_note", message.video_note),)
    return ()


def _source_url(origin: MessageOrigin | None) -> str | None:
    if isinstance(origin, MessageOriginChannel):
        return _message_link(origin.chat, origin.message_id)
    return None


def _message_link(chat: Chat, message_id: int) -> str:
    if chat.username:
        return f"https://t.me/{chat.username}/{message_id}"
    # Private channels: Bot API ids look like -1001234567890, t.me/c/ links use 1234567890.
    return f"https://t.me/c/{str(chat.id).removeprefix('-100')}/{message_id}"


def _source_name(origin: MessageOrigin | None) -> str | None:
    match origin:
        case MessageOriginChannel(chat=chat) | MessageOriginChat(sender_chat=chat):
            return chat.title
        case MessageOriginUser(sender_user=user):
            return user.full_name
        case MessageOriginHiddenUser(sender_user_name=name):
            return name
    return None
