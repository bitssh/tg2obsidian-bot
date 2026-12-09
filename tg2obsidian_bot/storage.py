from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Self

import aiosqlite

from tg2obsidian_bot.domain import AlbumItem, Media, Post, StoredMedia, StoredPost

# AUTOINCREMENT keeps ids from being reused after deletes: the plugin remembers delivered ids
# until the delete goes through, and a reused id would make it skip a new post.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    text TEXT NOT NULL,
    source_url TEXT,
    source_name TEXT,
    published_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS posts_by_user ON posts (user_id, id);
CREATE TABLE IF NOT EXISTS access_tokens (
    user_id INTEGER PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE
);
"""

# Migration N (1-based) runs on databases whose PRAGMA user_version is below N, then sets it to N.
_MIGRATIONS = [
    """
    ALTER TABLE posts ADD COLUMN album_id TEXT;
    -- Unix time from which the post is served: an album waits until all its items have arrived.
    ALTER TABLE posts ADD COLUMN ready_at REAL NOT NULL DEFAULT 0;
    -- NULLs are distinct, so posts without an album never collide here.
    CREATE UNIQUE INDEX posts_by_album ON posts (user_id, album_id);
    CREATE TABLE media (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        post_id INTEGER NOT NULL,
        position INTEGER NOT NULL,
        kind TEXT NOT NULL,
        file_id TEXT NOT NULL,
        mime_type TEXT NOT NULL,
        size INTEGER,
        duration INTEGER,
        thumbnail_file_id TEXT
    );
    CREATE INDEX media_by_post ON media (post_id, position, id);
    """,
]

_MEDIA_COLUMNS = "kind, file_id, mime_type, size, duration, thumbnail_file_id"


class SqliteStorage:
    """Implements both Inbox and TokenRepository on one SQLite file."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._db: aiosqlite.Connection | None = None

    async def __aenter__(self) -> Self:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self._path)
        await self._db.executescript(_SCHEMA)
        await self._db.commit()
        await self._migrate()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self._connection.close()

    @property
    def _connection(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("Storage is not opened; use 'async with'")
        return self._db

    async def _migrate(self) -> None:
        async with self._connection.execute("PRAGMA user_version") as cursor:
            row = await cursor.fetchone()
        version = row[0] if row else 0
        for number, script in enumerate(_MIGRATIONS[version:], start=version + 1):
            await self._connection.executescript(f"BEGIN; {script}; PRAGMA user_version = {number}; COMMIT;")

    async def add_post(self, user_id: int, post: Post) -> int:
        cursor = await self._connection.execute(
            "INSERT INTO posts (user_id, text, source_url, source_name, published_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, post.text, post.source_url, post.source_name, post.published_at.isoformat()),
        )
        post_id = cursor.lastrowid
        assert post_id is not None
        await self._add_media(post_id, 0, post.media)
        await self._connection.commit()
        return post_id

    async def add_album_item(self, user_id: int, item: AlbumItem, ready_at: datetime) -> int:
        post = item.post
        # A single statement, so concurrently handled items of one album can't create two posts.
        async with self._connection.execute(
            "INSERT INTO posts (user_id, text, source_url, source_name, published_at, album_id, ready_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (user_id, album_id) DO UPDATE SET "
            "text = CASE WHEN posts.text = '' THEN excluded.text ELSE posts.text END, "
            "ready_at = MAX(posts.ready_at, excluded.ready_at) "
            "RETURNING id",
            (
                user_id,
                post.text,
                post.source_url,
                post.source_name,
                post.published_at.isoformat(),
                item.album_id,
                ready_at.timestamp(),
            ),
        ) as cursor:
            row = await cursor.fetchone()
        assert row is not None
        post_id: int = row[0]
        await self._add_media(post_id, item.position, post.media)
        await self._connection.commit()
        return post_id

    async def _add_media(self, post_id: int, position: int, media: Sequence[Media]) -> None:
        await self._connection.executemany(
            f"INSERT INTO media (post_id, position, {_MEDIA_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (post_id, position, m.kind, m.file_id, m.mime_type, m.size, m.duration, m.thumbnail_file_id)
                for m in media
            ],
        )

    async def count_posts(self, user_id: int) -> int:
        async with self._connection.execute("SELECT COUNT(*) FROM posts WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
        return row[0] if row else 0

    async def pending_posts(self, user_id: int, limit: int, now: datetime) -> list[StoredPost]:
        async with self._connection.execute(
            "SELECT id, text, source_url, source_name, published_at FROM posts "
            "WHERE user_id = ? AND ready_at <= ? ORDER BY id LIMIT ?",
            (user_id, now.timestamp(), limit),
        ) as cursor:
            rows = await cursor.fetchall()
        media = await self._media_of([row[0] for row in rows])
        stored = []
        for post_id, text, source_url, source_name, published_at in rows:
            post_media = tuple(media[post_id])
            post = Post(
                text,
                source_url,
                source_name,
                datetime.fromisoformat(published_at),
                tuple(item.media for item in post_media),
            )
            stored.append(StoredPost(id=post_id, post=post, media=post_media))
        return stored

    async def _media_of(self, post_ids: list[int]) -> dict[int, list[StoredMedia]]:
        media: dict[int, list[StoredMedia]] = defaultdict(list)
        if not post_ids:
            return media
        placeholders = ", ".join("?" * len(post_ids))
        async with self._connection.execute(
            f"SELECT post_id, id, {_MEDIA_COLUMNS} FROM media WHERE post_id IN ({placeholders}) "
            "ORDER BY post_id, position, id",
            post_ids,
        ) as cursor:
            async for row in cursor:
                media[row[0]].append(StoredMedia(id=row[1], media=_media(row[2:])))
        return media

    async def find_media(self, user_id: int, post_id: int, media_id: int) -> Media | None:
        async with self._connection.execute(
            f"SELECT {_MEDIA_COLUMNS} FROM media JOIN posts ON posts.id = media.post_id "
            "WHERE media.id = ? AND media.post_id = ? AND posts.user_id = ?",
            (media_id, post_id, user_id),
        ) as cursor:
            row = await cursor.fetchone()
        return _media(row) if row else None

    async def delete_post(self, user_id: int, post_id: int) -> None:
        await self._connection.execute(
            "DELETE FROM media WHERE post_id IN (SELECT id FROM posts WHERE id = ? AND user_id = ?)",
            (post_id, user_id),
        )
        await self._connection.execute("DELETE FROM posts WHERE id = ? AND user_id = ?", (post_id, user_id))
        await self._connection.commit()

    async def set_token_hash(self, user_id: int, token_hash: str) -> None:
        await self._connection.execute(
            "INSERT INTO access_tokens (user_id, token_hash) VALUES (?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET token_hash = excluded.token_hash",
            (user_id, token_hash),
        )
        await self._connection.commit()

    async def find_user_id_by_token_hash(self, token_hash: str) -> int | None:
        async with self._connection.execute(
            "SELECT user_id FROM access_tokens WHERE token_hash = ?", (token_hash,)
        ) as cursor:
            row = await cursor.fetchone()
        return row[0] if row else None

    async def has_token(self, user_id: int) -> bool:
        async with self._connection.execute("SELECT 1 FROM access_tokens WHERE user_id = ?", (user_id,)) as cursor:
            return await cursor.fetchone() is not None


def _media(row: Sequence[Any]) -> Media:
    kind, file_id, mime_type, size, duration, thumbnail_file_id = row
    return Media(kind, file_id, mime_type, size, duration, thumbnail_file_id)
