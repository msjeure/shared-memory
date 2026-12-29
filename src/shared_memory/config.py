"""Settings, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


class ConfigError(RuntimeError):
    pass


def clean_database_url(url: str) -> str:
    """Drop libpq-only options that asyncpg would send to the server as settings."""
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k != "channel_binding"]
    return urlunsplit(parts._replace(query=urlencode(query)))


@dataclass(frozen=True)
class Config:
    database_url: str
    base_url: str = "http://127.0.0.1:8000"
    github_client_id: str = ""
    github_client_secret: str = ""
    owner_login: str = ""
    signing_key: str = ""
    no_auth: bool = False
    port: int = 8000

    @property
    def host(self) -> str:
        # Without a login, never listen on anything but this machine.
        return "127.0.0.1" if self.no_auth else "0.0.0.0"

    @classmethod
    def from_env(cls) -> Config:
        env = os.environ
        database_url = env.get("DATABASE_URL", "")
        if not database_url:
            raise ConfigError("DATABASE_URL is not set.")
        database_url = clean_database_url(database_url)
        port = int(env.get("PORT", "8000"))

        if env.get("LOCAL_NO_AUTH") == "1":
            return cls(database_url=database_url, no_auth=True, port=port)

        names = (
            "BASE_URL",
            "GITHUB_CLIENT_ID",
            "GITHUB_CLIENT_SECRET",
            "OWNER_GITHUB_LOGIN",
            "SIGNING_KEY",
        )
        missing = [n for n in names if not env.get(n, "").strip()]
        if missing:
            raise ConfigError(
                f"Missing settings: {', '.join(missing)}. "
                "For local testing without a login, set LOCAL_NO_AUTH=1."
            )
        if len(env["SIGNING_KEY"].strip()) < 32:
            raise ConfigError("SIGNING_KEY is too short. Use: openssl rand -hex 32")
        return cls(
            database_url=database_url,
            base_url=env["BASE_URL"].strip().rstrip("/").removesuffix("/mcp"),
            github_client_id=env["GITHUB_CLIENT_ID"].strip(),
            github_client_secret=env["GITHUB_CLIENT_SECRET"].strip(),
            owner_login=env["OWNER_GITHUB_LOGIN"].strip().lstrip("@"),
            signing_key=env["SIGNING_KEY"].strip(),
            port=port,
        )
