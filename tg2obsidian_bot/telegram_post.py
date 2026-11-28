from aiogram.types import (
    Chat,
    Message,
    MessageOrigin,
    MessageOriginChannel,
    MessageOriginChat,
    MessageOriginHiddenUser,
    MessageOriginUser,
)

from tg2obsidian_bot.domain import Post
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
    )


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
