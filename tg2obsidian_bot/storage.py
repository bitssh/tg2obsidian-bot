from datetime import datetime
from pathlib import Path
from typing import Self

import aiosqlite

from tg2obsidian_bot.domain import Post, StoredPost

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
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self._connection.close()

    @property
    def _connection(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("Storage is not opened; use 'async with'")
        return self._db

    async def add_post(self, user_id: int, post: Post) -> int:
        cursor = await self._connection.execute(
            "INSERT INTO posts (user_id, text, source_url, source_name, published_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, post.text, post.source_url, post.source_name, post.published_at.isoformat()),
        )
        await self._connection.commit()
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    async def count_posts(self, user_id: int) -> int:
        async with self._connection.execute("SELECT COUNT(*) FROM posts WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
        return row[0] if row else 0

    async def pending_posts(self, user_id: int, limit: int) -> list[StoredPost]:
        async with self._connection.execute(
            "SELECT id, text, source_url, source_name, published_at FROM posts WHERE user_id = ? ORDER BY id LIMIT ?",
            (user_id, limit),
        ) as cursor:
            rows = await cursor.fetchall()
        return [
            StoredPost(id=row[0], post=Post(row[1], row[2], row[3], datetime.fromisoformat(row[4]))) for row in rows
        ]

    async def delete_post(self, user_id: int, post_id: int) -> None:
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
