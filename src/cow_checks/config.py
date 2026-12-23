"""Settings read from environment variables (a local .env file is loaded if present)."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

DEFAULT_DATABASE_URL = "postgresql://cow:cow@localhost:5432/cow"


@dataclass(frozen=True)
class Settings:
    rpc_url: str
    database_url: str
    chunk_size: int


def load_settings() -> Settings:
    load_dotenv()
    rpc_url = os.environ.get("RPC_URL")
    if not rpc_url:
        raise SystemExit("RPC_URL is not set. Copy .env.example to .env and fill it in.")
    return Settings(
        rpc_url=rpc_url,
        database_url=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        chunk_size=int(os.environ.get("CHUNK_SIZE", "200")),
    )
