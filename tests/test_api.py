from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tg2obsidian_bot.api import create_api
from tg2obsidian_bot.domain import DOWNLOAD_LIMIT, AlbumItem, FileTooBigError, Media, Post
from tg2obsidian_bot.storage import SqliteStorage
from tg2obsidian_bot.tokens import hash_token

POST = Post(
    text="Привет",
    source_url="https://t.me/habr_com/7",
    source_name="Habr",
    published_at=datetime(2026, 11, 1, 9, 30, tzinfo=UTC),
)
VIDEO = Media("video", "video-file", "video/mp4", 1000, duration=12, thumbnail_file_id="thumb-file")
HUGE_VIDEO = Media("video", "huge-file", "video/mp4", DOWNLOAD_LIMIT + 1)
AUTH = {"Authorization": "Bearer secret"}


class FakeFiles:
    """Serves each file id as its own bytes, in two chunks."""

    async def open(self, file_id: str) -> AsyncIterator[bytes]:
        if file_id.startswith("huge"):
            raise FileTooBigError(file_id)
        return self._chunks(file_id.encode())

    async def _chunks(self, data: bytes) -> AsyncIterator[bytes]:
        yield data[:3]
        yield data[3:]


@pytest.fixture
async def storage(tmp_path):
    async with SqliteStorage(tmp_path / "bot.sqlite3") as storage:
        await storage.set_token_hash(1, hash_token("secret"))
        yield storage


@pytest.fixture
async def client(storage):
    async with TestClient(TestServer(create_api(inbox=storage, tokens=storage, files=FakeFiles()))) as client:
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
                "media": [],
            }
        ]
    }
    assert "Привет" in await response.text()


async def test_lists_media_with_what_the_bot_can_download(client, storage):
    await storage.add_post(1, Post("", None, None, POST.published_at, media=(VIDEO, HUGE_VIDEO)))

    response = await client.get("/api/v1/posts", headers=AUTH)

    media = (await response.json())["posts"][0]["media"]
    ids = [item.pop("id") for item in media]
    assert ids == sorted(ids)
    assert media == [
        {
            "kind": "video",
            "mime_type": "video/mp4",
            "size": 1000,
            "duration": 12,
            "has_thumbnail": True,
            "downloadable": True,
        },
        {
            "kind": "video",
            "mime_type": "video/mp4",
            "size": DOWNLOAD_LIMIT + 1,
            "duration": None,
            "has_thumbnail": False,
            "downloadable": False,
        },
    ]


async def test_albums_are_listed_once_they_settle(client, storage):
    item = AlbumItem("album", 1, Post("", None, None, POST.published_at, media=(VIDEO,)))
    await storage.add_album_item(1, item, ready_at=datetime(2999, 1, 1, tzinfo=UTC))

    response = await client.get("/api/v1/posts", headers=AUTH)

    assert await response.json() == {"posts": []}


async def test_downloads_media_and_its_thumbnail(client, storage):
    post_id = await storage.add_post(1, Post("", None, None, POST.published_at, media=(VIDEO,)))
    [stored] = await storage.pending_posts(1, 10, datetime.now(UTC))
    media_id = stored.media[0].id

    response = await client.get(f"/api/v1/posts/{post_id}/media/{media_id}", headers=AUTH)
    assert response.status == 200
    assert response.content_type == "video/mp4"
    assert await response.read() == b"video-file"

    response = await client.get(f"/api/v1/posts/{post_id}/media/{media_id}/thumbnail", headers=AUTH)
    assert response.status == 200
    assert response.content_type == "image/jpeg"
    assert await response.read() == b"thumb-file"


async def test_files_over_the_telegram_limit_answer_413(client, storage):
    post_id = await storage.add_post(1, Post("", None, None, POST.published_at, media=(HUGE_VIDEO,)))
    [stored] = await storage.pending_posts(1, 10, datetime.now(UTC))

    response = await client.get(f"/api/v1/posts/{post_id}/media/{stored.media[0].id}", headers=AUTH)

    assert response.status == 413


async def test_other_users_media_and_missing_thumbnails_are_not_found(client, storage):
    post_id = await storage.add_post(2, Post("", None, None, POST.published_at, media=(VIDEO,)))
    [stored] = await storage.pending_posts(2, 10, datetime.now(UTC))
    response = await client.get(f"/api/v1/posts/{post_id}/media/{stored.media[0].id}", headers=AUTH)
    assert response.status == 404

    own_id = await storage.add_post(1, Post("", None, None, POST.published_at, media=(HUGE_VIDEO,)))
    [own] = await storage.pending_posts(1, 10, datetime.now(UTC))
    response = await client.get(f"/api/v1/posts/{own_id}/media/{own.media[0].id}/thumbnail", headers=AUTH)
    assert response.status == 404


async def test_delete_acknowledges_a_post_and_is_idempotent(client, storage):
    post_id = await storage.add_post(1, POST)

    for _ in range(2):
        response = await client.delete(f"/api/v1/posts/{post_id}", headers=AUTH)
        assert response.status == 204
    assert await storage.count_posts(1) == 0
