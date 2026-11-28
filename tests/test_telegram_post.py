from datetime import UTC, datetime

from aiogram.types import Chat, Message, MessageEntity, MessageOriginChannel, MessageOriginUser, User

from tg2obsidian_bot.telegram_post import post_from_message

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
ORIGINAL = datetime(2026, 11, 1, 9, 30, tzinfo=UTC)
PRIVATE_CHAT = Chat(id=42, type="private")


def make_message(**fields) -> Message:
    return Message(message_id=1, date=NOW, chat=PRIVATE_CHAT, **fields)


def channel_origin(username: str | None) -> MessageOriginChannel:
    chat = Chat(id=-1001234567890, type="channel", title="Habr", username=username)
    return MessageOriginChannel(date=ORIGINAL, chat=chat, message_id=777)


def test_public_channel_post():
    post = post_from_message(make_message(text="Hello", forward_origin=channel_origin("habr_com")))
    assert post.source_url == "https://t.me/habr_com/777"
    assert post.source_name == "Habr"
    assert post.published_at == ORIGINAL


def test_private_channel_post_link():
    post = post_from_message(make_message(text="Hello", forward_origin=channel_origin(None)))
    assert post.source_url == "https://t.me/c/1234567890/777"


def test_forward_from_user_has_no_link():
    origin = MessageOriginUser(date=ORIGINAL, sender_user=User(id=1, is_bot=False, first_name="Ann"))
    post = post_from_message(make_message(text="Hi", forward_origin=origin))
    assert post.source_url is None
    assert post.source_name == "Ann"


def test_caption_entities_become_markdown():
    entities = [
        MessageEntity(type="bold", offset=0, length=5),
        MessageEntity(type="text_link", offset=5, length=4, url="https://habr.com/a"),
    ]
    post = post_from_message(make_message(caption="Read this now", caption_entities=entities))
    assert post.text == "**Read** [this](https://habr.com/a) now"
    assert post.source_url is None
    assert post.published_at == NOW
