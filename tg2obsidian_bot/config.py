import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    bot_token: str
    database_path: Path
    api_host: str
    api_port: int
    api_public_url: str | None

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            bot_token=os.environ["BOT_TOKEN"],
            database_path=Path(os.getenv("DATABASE_PATH", "data/bot.sqlite3")),
            api_host=os.getenv("API_HOST", "127.0.0.1"),
            api_port=int(os.getenv("API_PORT", "8080")),
            api_public_url=(os.getenv("API_PUBLIC_URL") or "").rstrip("/") or None,
        )
