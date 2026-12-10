from datetime import UTC, datetime

from aiogram.types import (
    Chat,
    Message,
    MessageEntity,
    MessageOriginChannel,
    MessageOriginUser,
    PhotoSize,
    RichMessage,
    User,
    Video,
    VideoNote,
)

from tg2obsidian_bot.domain import Media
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


def test_photo_keeps_the_largest_size():
    photo = [
        PhotoSize(file_id="small", file_unique_id="s", width=90, height=60, file_size=1000),
        PhotoSize(file_id="large", file_unique_id="l", width=1280, height=853, file_size=90000),
    ]
    post = post_from_message(make_message(photo=photo))
    assert post.text == ""
    assert post.media == (Media("photo", "large", "image/jpeg", 90000),)


def test_video_with_thumbnail():
    thumbnail = PhotoSize(file_id="thumb", file_unique_id="t", width=320, height=180)
    video = Video(
        file_id="video",
        file_unique_id="v",
        width=1920,
        height=1080,
        duration=42,
        mime_type="video/quicktime",
        file_size=5_000_000,
        thumbnail=thumbnail,
    )
    post = post_from_message(make_message(video=video, caption="Watch"))
    assert post.text == "Watch"
    assert post.media == (Media("video", "video", "video/quicktime", 5_000_000, 42, "thumb"),)


def test_video_note_is_mp4():
    note = VideoNote(file_id="round", file_unique_id="r", length=384, duration=9)
    post = post_from_message(make_message(video_note=note))
    assert post.media == (Media("video_note", "round", "video/mp4", None, 9, None),)


def test_text_post_has_no_media():
    assert post_from_message(make_message(text="Hello")).media == ()


def test_forwarded_rich_message_post():
    rich = RichMessage.model_validate({"blocks": [{"type": "heading", "text": "Long read", "size": 1}]})
    post = post_from_message(make_message(rich_message=rich, forward_origin=channel_origin("habr_com")))
    assert post.text == "# Long read"
    assert post.source_url == "https://t.me/habr_com/777"
