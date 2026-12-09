from aiogram.types import (
    Animation,
    Chat,
    Message,
    MessageOrigin,
    MessageOriginChannel,
    MessageOriginChat,
    MessageOriginHiddenUser,
    MessageOriginUser,
    Video,
    VideoNote,
)

from tg2obsidian_bot.domain import Media, MediaKind, Post
from tg2obsidian_bot.markdown import obsidian_markdown


def post_from_message(message: Message) -> Post:
    if message.text is not None:
        text, entities = message.text, message.entities
    else:
        text, entities = message.caption or "", message.caption_entities

    origin = message.forward_origin
    return Post(
        text=obsidian_markdown.unparse(text, entities),
        source_url=_source_url(origin),
        source_name=_source_name(origin),
        published_at=origin.date if origin else message.date,
        media=_media(message),
    )


def _media(message: Message) -> tuple[Media, ...]:
    if message.photo:
        # Telegram sends every photo in several sizes, smallest first; photos are always JPEG.
        largest = message.photo[-1]
        return (Media("photo", largest.file_id, "image/jpeg", largest.file_size),)
    if message.video:
        return (_video("video", message.video),)
    if message.animation:
        return (_video("animation", message.animation),)
    if message.video_note:
        return (_video("video_note", message.video_note),)
    return ()


def _video(kind: MediaKind, video: Video | Animation | VideoNote) -> Media:
    # GIFs come as MP4 animations; video notes have no MIME type and are always MP4.
    mime_type = getattr(video, "mime_type", None) or "video/mp4"
    thumbnail = video.thumbnail.file_id if video.thumbnail else None
    return Media(kind, video.file_id, mime_type, video.file_size, video.duration, thumbnail)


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
