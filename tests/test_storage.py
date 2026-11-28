from datetime import UTC, datetime

from tg2obsidian_bot.domain import Post
from tg2obsidian_bot.storage import SqliteStorage

POST = Post(
    text="Привет",
    source_url="https://t.me/habr_com/7",
    source_name="Habr",
    published_at=datetime(2026, 11, 1, 9, 30, tzinfo=UTC),
)


async def test_posts_are_queued_per_user_in_order(tmp_path):
    async with SqliteStorage(tmp_path / "db" / "bot.sqlite3") as storage:
        first = await storage.add_post(1, POST)
        second = await storage.add_post(1, Post("Second", None, None, POST.published_at))
        await storage.add_post(2, POST)

        pending = await storage.pending_posts(1, limit=10)
        assert [stored.id for stored in pending] == [first, second]
        assert pending[0].post == POST
        assert await storage.count_posts(1) == 2
        assert len(await storage.pending_posts(1, limit=1)) == 1


async def test_delete_only_touches_own_posts(tmp_path):
    async with SqliteStorage(tmp_path / "bot.sqlite3") as storage:
        post_id = await storage.add_post(1, POST)
        await storage.delete_post(2, post_id)
        assert await storage.count_posts(1) == 1
        await storage.delete_post(1, post_id)
        await storage.delete_post(1, post_id)
        assert await storage.count_posts(1) == 0


async def test_ids_are_not_reused_after_delete(tmp_path):
    async with SqliteStorage(tmp_path / "bot.sqlite3") as storage:
        post_id = await storage.add_post(1, POST)
        await storage.delete_post(1, post_id)
        assert await storage.add_post(1, POST) > post_id


async def test_new_token_replaces_the_old_one(tmp_path):
    async with SqliteStorage(tmp_path / "bot.sqlite3") as storage:
        assert not await storage.has_token(1)
        await storage.set_token_hash(1, "old")
        await storage.set_token_hash(1, "new")

        assert await storage.find_user_id_by_token_hash("old") is None
        assert await storage.find_user_id_by_token_hash("new") == 1
        assert await storage.has_token(1)
