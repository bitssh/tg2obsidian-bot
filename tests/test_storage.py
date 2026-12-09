import asyncio
import sqlite3
from datetime import UTC, datetime, timedelta

from tg2obsidian_bot.domain import AlbumItem, Media, Post
from tg2obsidian_bot.storage import SqliteStorage

POST = Post(
    text="Привет",
    source_url="https://t.me/habr_com/7",
    source_name="Habr",
    published_at=datetime(2026, 11, 1, 9, 30, tzinfo=UTC),
)
NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
PHOTO = Media("photo", "photo-file", "image/jpeg", 2000)
VIDEO = Media("video", "video-file", "video/mp4", 5000, duration=7, thumbnail_file_id="thumb-file")


def album_item(position: int, text: str, media: Media) -> AlbumItem:
    return AlbumItem("album-1", position, Post(text, POST.source_url, POST.source_name, POST.published_at, (media,)))


async def test_posts_are_queued_per_user_in_order(tmp_path):
    async with SqliteStorage(tmp_path / "db" / "bot.sqlite3") as storage:
        first = await storage.add_post(1, POST)
        second = await storage.add_post(1, Post("Second", None, None, POST.published_at))
        await storage.add_post(2, POST)

        pending = await storage.pending_posts(1, limit=10, now=NOW)
        assert [stored.id for stored in pending] == [first, second]
        assert pending[0].post == POST
        assert await storage.count_posts(1) == 2
        assert len(await storage.pending_posts(1, limit=1, now=NOW)) == 1


async def test_media_is_stored_with_its_post(tmp_path):
    async with SqliteStorage(tmp_path / "bot.sqlite3") as storage:
        post = Post("", None, None, POST.published_at, media=(VIDEO,))
        post_id = await storage.add_post(1, post)

        [stored] = await storage.pending_posts(1, limit=10, now=NOW)

        assert stored.post == post
        assert [item.media for item in stored.media] == [VIDEO]
        assert await storage.find_media(1, post_id, stored.media[0].id) == VIDEO
        assert await storage.find_media(2, post_id, stored.media[0].id) is None


async def test_album_items_make_one_post_in_message_order(tmp_path):
    async with SqliteStorage(tmp_path / "bot.sqlite3") as storage:
        ready_at = NOW + timedelta(seconds=3)
        # Updates are handled concurrently: the captioned first item may come last.
        ids = await asyncio.gather(
            storage.add_album_item(1, album_item(12, "", VIDEO), ready_at),
            storage.add_album_item(1, album_item(11, "Caption", PHOTO), ready_at - timedelta(seconds=1)),
            storage.add_album_item(2, album_item(11, "", PHOTO), ready_at),
        )

        assert ids[0] == ids[1] != ids[2]
        assert await storage.pending_posts(1, limit=10, now=NOW) == []
        [stored] = await storage.pending_posts(1, limit=10, now=ready_at)
        assert stored.post.text == "Caption"
        assert stored.post.source_url == POST.source_url
        assert stored.post.media == (PHOTO, VIDEO)


async def test_delete_only_touches_own_posts(tmp_path):
    async with SqliteStorage(tmp_path / "bot.sqlite3") as storage:
        post_id = await storage.add_post(1, Post("", None, None, POST.published_at, media=(PHOTO,)))
        [stored] = await storage.pending_posts(1, limit=10, now=NOW)
        await storage.delete_post(2, post_id)
        assert await storage.count_posts(1) == 1
        await storage.delete_post(1, post_id)
        await storage.delete_post(1, post_id)
        assert await storage.count_posts(1) == 0
        assert await storage.find_media(1, post_id, stored.media[0].id) is None


async def test_ids_are_not_reused_after_delete(tmp_path):
    async with SqliteStorage(tmp_path / "bot.sqlite3") as storage:
        post_id = await storage.add_post(1, POST)
        await storage.delete_post(1, post_id)
        assert await storage.add_post(1, POST) > post_id


async def test_databases_from_before_media_are_migrated(tmp_path):
    path = tmp_path / "bot.sqlite3"
    with sqlite3.connect(path) as db:
        db.executescript(
            "CREATE TABLE posts (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, "
            "text TEXT NOT NULL, source_url TEXT, source_name TEXT, published_at TEXT NOT NULL);"
        )
        db.execute(
            "INSERT INTO posts (user_id, text, published_at) VALUES (1, 'Old', ?)", (POST.published_at.isoformat(),)
        )
    db.close()

    for _ in range(2):
        async with SqliteStorage(path) as storage:
            [old] = await storage.pending_posts(1, limit=10, now=NOW)
            assert old.post.text == "Old"
            assert old.media == ()
    async with SqliteStorage(path) as storage:
        await storage.add_album_item(1, album_item(1, "New", PHOTO), NOW)
        assert await storage.count_posts(1) == 2


async def test_new_token_replaces_the_old_one(tmp_path):
    async with SqliteStorage(tmp_path / "bot.sqlite3") as storage:
        assert not await storage.has_token(1)
        await storage.set_token_hash(1, "old")
        await storage.set_token_hash(1, "new")

        assert await storage.find_user_id_by_token_hash("old") is None
        assert await storage.find_user_id_by_token_hash("new") == 1
        assert await storage.has_token(1)
