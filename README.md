# tg2obsidian_bot

Telegram bot that collects forwarded posts for your Obsidian vault. Forward a post, and the Telegram Post Inbox
Obsidian plugin (repo `tg2obsidian-plugin`) fetches it and turns it into a note with:

- a short title (also used as the filename)
- the original text, with Telegram formatting converted to Markdown
- `source` link to the original post, `channel` name, `created` date as Obsidian properties
- tags chosen only from the tag list in the plugin settings
- the post's photos and videos (also albums), embedded in the note

The bot stores posts only until the plugin has fetched them. It needs no AI: titles and tags are made by the plugin
(through LiteLLM). The bot works in private chats only.

Built with [aiogram 3](https://docs.aiogram.dev/) (Telegram Bot API 10.5) and aiohttp.

## Commands

| Command | What it does |
|---|---|
| `/connect` | gives you the server URL and an access token for the plugin; replaces your previous token |
| `/help` | usage |

Forwarded posts get a 👌 reaction once they are saved. Each user can have up to 1000 posts waiting.

Posts can have photos, videos, GIFs or round video messages, with or without a caption. An album becomes one post;
the plugin gets it 3 seconds after its last item arrived. The bot keeps only Telegram's file ids and streams the files
to the plugin on request, so nothing is stored on its disk. Telegram doesn't let bots download files over 20 MB: the bot
says so when such a video arrives, and the plugin puts the video's preview image and a link into the note.

## Run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # set BOT_TOKEN from @BotFather and API_PUBLIC_URL
python -m tg2obsidian_bot
```

On Windows (PowerShell):

```powershell
py -m venv .venv; .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy .env.example .env   # set BOT_TOKEN from @BotFather and API_PUBLIC_URL
python -m tg2obsidian_bot
```

(In cmd.exe, activate with `.venv\Scripts\activate.bat` instead.)

The bot long-polls Telegram and serves the inbox API on `API_HOST:API_PORT` (default `127.0.0.1:8080`).

### HTTPS

Put the API behind an HTTPS reverse proxy: access tokens are sent with every request. With [Caddy](https://caddyserver.com/)
and a domain pointing at the server, this `Caddyfile` is enough (Caddy gets the certificate itself):

```
bot.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

Set `API_PUBLIC_URL=https://bot.example.com` so `/connect` shows the right address.

## Inbox API

Every request needs `Authorization: Bearer <token>` from `/connect`; otherwise the answer is `401`.

`GET /api/v1/posts` returns the oldest 50 waiting posts of the token's owner:

```json
{
  "posts": [
    {
      "id": 12,
      "text": "Original post text as Markdown",
      "source_url": "https://t.me/habr_com/7",
      "source_name": "Habr",
      "published_at": "2026-11-28T13:43:00+00:00",
      "media": [
        {
          "id": 5,
          "kind": "video",
          "mime_type": "video/mp4",
          "size": 4200000,
          "duration": 42,
          "has_thumbnail": true,
          "downloadable": true
        }
      ]
    }
  ]
}
```

`source_url` and `source_name` can be `null`. Ids only grow and are never reused. `media` is in message order; `kind` is
`photo`, `video`, `animation` (GIF) or `video_note`. `size` (bytes) and `duration` (seconds) can be `null`.
`downloadable` is `false` when Telegram reported a size over 20 MB. Albums are listed only once all their items arrived.

`GET /api/v1/posts/{id}/media/{media_id}` streams the file with its `Content-Type`.
`GET /api/v1/posts/{id}/media/{media_id}/thumbnail` streams the video's JPEG preview (`404` if it has none). Both
answer `413` when Telegram refuses the file for being over 20 MB, and `404` once the post is acknowledged.

`DELETE /api/v1/posts/{id}` acknowledges a post after its note was written; it is removed from the bot. Answers `204`,
also when the post is already gone, so the plugin can safely retry.

## Structure

```
tg2obsidian_bot/
  __main__.py       wiring: settings, storage, dispatcher, API server
  config.py         settings from environment
  domain.py         Post / Media / AlbumItem + Inbox, FileSource and TokenRepository protocols
  telegram_post.py  Telegram Message -> Post (text, media, source link, channel)
  telegram_files.py FileSource: streams files from the Bot API
  markdown.py       Telegram entities -> Obsidian Markdown
  rich_markdown.py  Rich Text Editor posts (block trees) -> Obsidian Markdown
  telegram_media.py Photos and videos -> Media
  storage.py        posts, media, albums and access token hashes in SQLite (migrated with PRAGMA user_version)
  tokens.py         access token generation and hashing
  api.py            aiohttp inbox API for the Obsidian plugin
  handlers/         aiogram routers for commands and posts
```

## Tests

```bash
pytest
ruff check . && ruff format --check .
```
