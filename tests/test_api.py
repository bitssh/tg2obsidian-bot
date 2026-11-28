from datetime import UTC, datetime

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tg2obsidian_bot.api import create_api
from tg2obsidian_bot.domain import Post
from tg2obsidian_bot.storage import SqliteStorage
from tg2obsidian_bot.tokens import hash_token

POST = Post(
    text="Привет",
    source_url="https://t.me/habr_com/7",
    source_name="Habr",
    published_at=datetime(2026, 11, 1, 9, 30, tzinfo=UTC),
)
AUTH = {"Authorization": "Bearer secret"}


@pytest.fixture
async def storage(tmp_path):
    async with SqliteStorage(tmp_path / "bot.sqlite3") as storage:
        await storage.set_token_hash(1, hash_token("secret"))
        yield storage


@pytest.fixture
async def client(storage):
    async with TestClient(TestServer(create_api(inbox=storage, tokens=storage))) as client:
        yield client


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "secret"}])
async def test_requests_need_a_known_token(client, headers):
    response = await client.get("/api/v1/posts", headers=headers)
    assert response.status == 401


async def test_lists_only_the_token_owners_posts(client, storage):
    post_id = await storage.add_post(1, POST)
    await storage.add_post(2, POST)

    response = await client.get("/api/v1/posts", headers=AUTH)

    assert response.status == 200
    assert await response.json() == {
        "posts": [
            {
                "id": post_id,
                "text": "Привет",
                "source_url": "https://t.me/habr_com/7",
                "source_name": "Habr",
                "published_at": "2026-11-01T09:30:00+00:00",
            }
        ]
    }
    assert "Привет" in await response.text()


async def test_delete_acknowledges_a_post_and_is_idempotent(client, storage):
    post_id = await storage.add_post(1, POST)

    for _ in range(2):
        response = await client.delete(f"/api/v1/posts/{post_id}", headers=AUTH)
        assert response.status == 204
    assert await storage.count_posts(1) == 0
