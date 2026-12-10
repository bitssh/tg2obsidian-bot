from aiogram.types import Animation, PhotoSize, Video, VideoNote

from tg2obsidian_bot.domain import Media, MediaKind


def photo_media(sizes: list[PhotoSize]) -> Media:
    # Telegram sends every photo in several sizes, smallest first; photos are always JPEG.
    largest = sizes[-1]
    return Media("photo", largest.file_id, "image/jpeg", largest.file_size)


def video_media(kind: MediaKind, video: Video | Animation | VideoNote) -> Media:
    # GIFs come as MP4 animations; video notes have no MIME type and are always MP4.
    mime_type = getattr(video, "mime_type", None) or "video/mp4"
    thumbnail = video.thumbnail.file_id if video.thumbnail else None
    return Media(kind, video.file_id, mime_type, video.file_size, video.duration, thumbnail)
