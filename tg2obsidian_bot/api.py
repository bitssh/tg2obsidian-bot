import json
from functools import partial
from typing import Any

from aiohttp import web
from aiohttp.typedefs import Handler

from tg2obsidian_bot.domain import Inbox, StoredPost, TokenRepository
from tg2obsidian_bot.tokens import hash_token

PAGE_SIZE = 50

INBOX = web.AppKey("inbox", Inbox)
TOKENS = web.AppKey("tokens", TokenRepository)
_USER_ID = web.RequestKey("user_id", int)
_BEARER = "Bearer "

# Post texts are mostly non-ASCII (Cyrillic, emoji); \u escapes would multiply the payload size.
_json_response = partial(web.json_response, dumps=partial(json.dumps, ensure_ascii=False))


def create_api(inbox: Inbox, tokens: TokenRepository) -> web.Application:
    app = web.Application(middlewares=[_authenticate])
    app[INBOX] = inbox
    app[TOKENS] = tokens
    app.router.add_get("/api/v1/posts", list_posts)
    app.router.add_delete(r"/api/v1/posts/{post_id:\d+}", delete_post)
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
    posts = await request.app[INBOX].pending_posts(request[_USER_ID], PAGE_SIZE)
    return _json_response({"posts": [_serialize(post) for post in posts]})


async def delete_post(request: web.Request) -> web.Response:
    # Idempotent on purpose: the plugin retries deletes that may have already gone through.
    await request.app[INBOX].delete_post(request[_USER_ID], int(request.match_info["post_id"]))
    return web.Response(status=204)


def _serialize(stored: StoredPost) -> dict[str, Any]:
    post = stored.post
    return {
        "id": stored.id,
        "text": post.text,
        "source_url": post.source_url,
        "source_name": post.source_name,
        "published_at": post.published_at.isoformat(),
    }
