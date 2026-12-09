import json
from datetime import UTC, datetime
from functools import partial
from typing import Any

from aiohttp import web
from aiohttp.typedefs import Handler

from tg2obsidian_bot.domain import (
    DOWNLOAD_LIMIT,
    FileSource,
    FileTooBigError,
    Inbox,
    Media,
    StoredPost,
    TokenRepository,
)
from tg2obsidian_bot.tokens import hash_token

PAGE_SIZE = 50

INBOX = web.AppKey("inbox", Inbox)
TOKENS = web.AppKey("tokens", TokenRepository)
FILES = web.AppKey("files", FileSource)
_USER_ID = web.RequestKey("user_id", int)
_BEARER = "Bearer "

# Post texts are mostly non-ASCII (Cyrillic, emoji); \u escapes would multiply the payload size.
_json_response = partial(web.json_response, dumps=partial(json.dumps, ensure_ascii=False))


def create_api(inbox: Inbox, tokens: TokenRepository, files: FileSource) -> web.Application:
    app = web.Application(middlewares=[_authenticate])
    app[INBOX] = inbox
    app[TOKENS] = tokens
    app[FILES] = files
    app.router.add_get("/api/v1/posts", list_posts)
    app.router.add_delete(r"/api/v1/posts/{post_id:\d+}", delete_post)
    app.router.add_get(r"/api/v1/posts/{post_id:\d+}/media/{media_id:\d+}", download_media)
    app.router.add_get(r"/api/v1/posts/{post_id:\d+}/media/{media_id:\d+}/thumbnail", download_thumbnail)
    return app


@web.middleware
async def _authenticate(request: web.Request, handler: Handler) -> web.StreamResponse:
    header = request.headers.get("Authorization", "")
    token = header.removeprefix(_BEARER).strip() if header.startswith(_BEARER) else ""
    user_id = await request.app[TOKENS].find_user_id_by_token_hash(hash_token(token)) if token else None
    if user_id is None:
        return _json_response({"error": "Missing or unknown access token; send /connect to the bot"}, status=401)
    request[_USER_ID] = user_id
    return await handler(request)


async def list_posts(request: web.Request) -> web.Response:
    posts = await request.app[INBOX].pending_posts(request[_USER_ID], PAGE_SIZE, now=datetime.now(UTC))
    return _json_response({"posts": [_serialize(post) for post in posts]})


async def delete_post(request: web.Request) -> web.Response:
    # Idempotent on purpose: the plugin retries deletes that may have already gone through.
    await request.app[INBOX].delete_post(request[_USER_ID], int(request.match_info["post_id"]))
    return web.Response(status=204)


async def download_media(request: web.Request) -> web.StreamResponse:
    media = await _find_media(request)
    if media is None:
        return _not_found()
    return await _send_file(request, media.file_id, media.mime_type)


async def download_thumbnail(request: web.Request) -> web.StreamResponse:
    media = await _find_media(request)
    if media is None or media.thumbnail_file_id is None:
        return _not_found()
    # Telegram makes every thumbnail a JPEG.
    return await _send_file(request, media.thumbnail_file_id, "image/jpeg")


async def _find_media(request: web.Request) -> Media | None:
    post_id, media_id = int(request.match_info["post_id"]), int(request.match_info["media_id"])
    return await request.app[INBOX].find_media(request[_USER_ID], post_id, media_id)


def _not_found() -> web.Response:
    return _json_response({"error": "No such media; its post may be acknowledged already"}, status=404)


async def _send_file(request: web.Request, file_id: str, mime_type: str) -> web.StreamResponse:
    try:
        chunks = await request.app[FILES].open(file_id)
    except FileTooBigError:
        return _json_response({"error": "Telegram doesn't let bots download files over 20 MB"}, status=413)
    # Streamed through: a video is never held in the bot's memory or written to its disk.
    response = web.StreamResponse(headers={"Content-Type": mime_type})
    await response.prepare(request)
    async for chunk in chunks:
        await response.write(chunk)
    await response.write_eof()
    return response


def _serialize(stored: StoredPost) -> dict[str, Any]:
    post = stored.post
    return {
        "id": stored.id,
        "text": post.text,
        "source_url": post.source_url,
        "source_name": post.source_name,
        "published_at": post.published_at.isoformat(),
        "media": [
            {
                "id": item.id,
                "kind": item.media.kind,
                "mime_type": item.media.mime_type,
                "size": item.media.size,
                "duration": item.media.duration,
                "has_thumbnail": item.media.thumbnail_file_id is not None,
                # Telegram reports most sizes up front, so the plugin can skip what the bot can't fetch.
                "downloadable": item.media.size is None or item.media.size <= DOWNLOAD_LIMIT,
            }
            for item in stored.media
        ],
    }
