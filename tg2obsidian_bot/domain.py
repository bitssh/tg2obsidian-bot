from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class Post:
    text: str
    source_url: str | None
    source_name: str | None
    published_at: datetime


@dataclass(frozen=True)
class StoredPost:
    id: int
    post: Post


class Inbox(Protocol):
    """Per-user queue of posts waiting for the Obsidian plugin."""

    async def add_post(self, user_id: int, post: Post) -> int: ...

    async def count_posts(self, user_id: int) -> int: ...

    async def pending_posts(self, user_id: int, limit: int) -> list[StoredPost]: ...

    async def delete_post(self, user_id: int, post_id: int) -> None: ...


class TokenRepository(Protocol):
    """One plugin access token per user, stored as a hash."""

    async def set_token_hash(self, user_id: int, token_hash: str) -> None: ...

    async def find_user_id_by_token_hash(self, token_hash: str) -> int | None: ...

    async def has_token(self, user_id: int) -> bool: ...
