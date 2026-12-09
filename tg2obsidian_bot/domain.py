from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

MediaKind = Literal["photo", "video", "animation", "video_note"]

# The Bot API refuses to give bots files larger than this.
DOWNLOAD_LIMIT = 20 * 1024 * 1024


@dataclass(frozen=True)
class Media:
    """A photo or video attached to a post. Only Telegram's file ids are kept: the files stay on Telegram's servers."""

    kind: MediaKind
    file_id: str
    mime_type: str
    size: int | None
    duration: int | None = None
    thumbnail_file_id: str | None = None


@dataclass(frozen=True)
class Post:
    text: str
    source_url: str | None
    source_name: str | None
    published_at: datetime
    media: tuple[Media, ...] = ()


@dataclass(frozen=True)
class AlbumItem:
    """One message of a Telegram album: every photo or video comes as its own message, only one has the caption."""

    album_id: str
    # The item's message id: album items are numbered in order, but their updates can be handled out of order.
    position: int
    post: Post


@dataclass(frozen=True)
class StoredMedia:
    id: int
    media: Media


@dataclass(frozen=True)
class StoredPost:
    id: int
    post: Post
    media: tuple[StoredMedia, ...] = ()


class Inbox(Protocol):
    """Per-user queue of posts waiting for the Obsidian plugin."""

    async def add_post(self, user_id: int, post: Post) -> int: ...

    async def add_album_item(self, user_id: int, item: AlbumItem, ready_at: datetime) -> int:
        """Adds the item to its album's post, creating the post for the first item; returns the post id.

        The post is served only from ready_at on, so the plugin doesn't fetch an album before all its items arrived.
        """
        ...

    async def count_posts(self, user_id: int) -> int: ...

    async def pending_posts(self, user_id: int, limit: int, now: datetime) -> list[StoredPost]: ...

    async def find_media(self, user_id: int, post_id: int, media_id: int) -> Media | None: ...

    async def delete_post(self, user_id: int, post_id: int) -> None: ...


class FileTooBigError(Exception):
    """Telegram doesn't let bots download files over 20 MB."""


class FileSource(Protocol):
    """Downloads files from Telegram."""

    async def open(self, file_id: str) -> AsyncIterator[bytes]:
        """Starts the download and returns the file's chunks; raises FileTooBigError before any chunk."""
        ...


class TokenRepository(Protocol):
    """One plugin access token per user, stored as a hash."""

    async def set_token_hash(self, user_id: int, token_hash: str) -> None: ...

    async def find_user_id_by_token_hash(self, token_hash: str) -> int | None: ...

    async def has_token(self, user_id: int) -> bool: ...
