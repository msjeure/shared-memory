"""GitHub login that lets exactly one account in."""

from __future__ import annotations

import logging

from cryptography.fernet import Fernet
from fastmcp.server.auth import AccessToken
from fastmcp.server.auth.jwt_issuer import derive_jwt_key
from fastmcp.server.auth.providers.github import GitHubProvider
from key_value.aio.stores.postgresql import PostgreSQLStore
from key_value.aio.wrappers.encryption import FernetEncryptionWrapper

from .config import Config

logger = logging.getLogger(__name__)

_PLATFORMS = {
    "claude": "claude",
    "anthropic": "claude",
    "chatgpt": "chatgpt",
    "openai": "chatgpt",
    "gemini": "gemini",
    "google": "gemini",
    "grok": "grok",
    "xai": "grok",
}


def platform_name(client_name: str | None) -> str:
    """Turn the name an assistant registered under into a short label."""
    name = (client_name or "").strip()
    for keyword, platform in _PLATFORMS.items():
        if keyword in name.lower():
            return platform
    return name[:40] or "unknown"


class OwnerOnlyGitHub(GitHubProvider):
    def __init__(self, *, owner_login: str, **kwargs):
        super().__init__(**kwargs)
        self._owner = owner_login.casefold()

    async def load_access_token(self, token: str) -> AccessToken | None:
        access = await super().load_access_token(token)
        if access is None:
            return None
        login = str(access.claims.get("login") or "")
        if login.casefold() != self._owner:
            logger.warning("Refused GitHub account %r: not the owner", login)
            return None
        # The assistant's own registration says where a memory came from, so
        # the model never has to be trusted to label it.
        client_id = self.jwt_issuer.verify_token(token).get("client_id")
        client = await self.get_client(str(client_id)) if client_id else None
        claims = {**access.claims, "platform": platform_name(client and client.client_name)}
        return access.model_copy(update={"claims": claims})


def build_auth(config: Config) -> OwnerOnlyGitHub:
    key = derive_jwt_key(
        high_entropy_material=config.signing_key, salt="shared-memory-token-storage"
    )
    # Logins live in Postgres, encrypted, so a redeploy does not sign everyone out.
    storage = FernetEncryptionWrapper(
        key_value=PostgreSQLStore(url=config.database_url, table_name="oauth_state"),
        fernet=Fernet(key),
        raise_on_decryption_error=False,
    )
    return OwnerOnlyGitHub(
        owner_login=config.owner_login,
        client_id=config.github_client_id,
        client_secret=config.github_client_secret,
        base_url=config.base_url,
        required_scopes=["read:user"],
        jwt_signing_key=config.signing_key,
        client_storage=storage,
        cache_ttl_seconds=300,
    )
