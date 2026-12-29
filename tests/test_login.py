"""The full sign-in an assistant goes through, with GitHub itself faked."""

import base64
import hashlib
import re
from contextlib import asynccontextmanager
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from fastmcp import Client
from fastmcp.server.auth import AccessToken
from fastmcp.server.auth.providers.github import GitHubTokenVerifier

from shared_memory.auth import OwnerOnlyGitHub
from shared_memory.server import create_app


@pytest.fixture
def github(monkeypatch):
    """Pretend GitHub: whoever `who["login"]` names is the one signing in."""
    who = {"login": "owner"}

    @asynccontextmanager
    async def upstream(self):
        class Fake:
            async def fetch_token(self, url, **_):
                return {"access_token": who["login"], "token_type": "bearer"}

        yield Fake()

    async def verify(self, token):
        return AccessToken(
            token=token, client_id="1", scopes=["read:user"], subject="1",
            claims={"sub": "1", "login": token},
        )

    monkeypatch.setattr(OwnerOnlyGitHub, "_upstream_oauth_client", upstream)
    monkeypatch.setattr(GitHubTokenVerifier, "verify_token", verify)
    return who


def sign_in(base: str, client_name: str) -> str:
    callback = "https://assistant.example/callback"
    verifier = "v" * 64
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    with httpx2.Client(base_url=base) as web:
        client = web.post("/register", json={
            "client_name": client_name, "redirect_uris": [callback],
            "token_endpoint_auth_method": "none",
        }).raise_for_status().json()
        page = web.get("/authorize", params={
            "response_type": "code", "client_id": client["client_id"],
            "redirect_uri": callback, "state": "s", "code_challenge_method": "S256",
            "code_challenge": challenge.rstrip(b"=").decode(), "resource": f"{base}/mcp",
        }, follow_redirects=True).raise_for_status()
        fields = dict(re.findall(r'name="(txn_id|csrf_token)"\s+value="([^"]+)"', page.text))
        to_github = web.post(str(page.url), data={**fields, "action": "approve"})
        asked = parse_qs(urlsplit(to_github.headers["location"]).query)
        assert asked["scope"] == ["read:user"]
        back = web.get("/auth/callback", params={"code": "c", "state": asked["state"][0]})
        code = parse_qs(urlsplit(back.headers["location"]).query)["code"][0]
        return web.post("/token", data={
            "grant_type": "authorization_code", "code": code, "redirect_uri": callback,
            "client_id": client["client_id"], "code_verifier": verifier,
        }).raise_for_status().json()["access_token"]


def status(base: str, token: str | None) -> int:
    headers = {"Accept": "application/json, text/event-stream"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    return httpx2.post(f"{base}/mcp", headers=headers, json=body).status_code


async def test_owner_gets_in_and_the_source_is_recorded(public_config, serve, github):
    serve(create_app(public_config), public_config.port)
    for name in ("Claude", "ChatGPT"):
        token = sign_in(public_config.base_url, name)
        async with Client(f"{public_config.base_url}/mcp", auth=token) as client:
            saved = (await client.call_tool(
                "save_memory", {"content": f"Tried {name}", "category": "fact"}
            )).data
            assert saved["memory"]["source"] == name.lower()


async def test_everyone_else_stays_out(public_config, serve, github):
    serve(create_app(public_config), public_config.port)
    base = public_config.base_url
    assert status(base, None) == 401
    assert status(base, "made-up") == 401
    # GitHub accepts this person. The server still must not.
    github["login"] = "stranger"
    assert status(base, sign_in(base, "Claude")) == 401


async def test_login_survives_a_restart(public_config, serve, github):
    stop = serve(create_app(public_config), public_config.port)
    token = sign_in(public_config.base_url, "Claude")
    assert status(public_config.base_url, token) == 200
    stop()
    serve(create_app(public_config), public_config.port)
    assert status(public_config.base_url, token) == 200


async def test_tokens_are_encrypted_in_the_database(public_config, serve, github, store):
    github["login"] = "owner"
    serve(create_app(public_config), public_config.port)
    sign_in(public_config.base_url, "Claude")
    rows = await store.pool.fetch("SELECT value::text AS v FROM oauth_state")
    assert rows and not any("access_token" in r["v"] for r in rows)


def test_assistants_can_discover_the_login(public_config, serve):
    serve(create_app(public_config), public_config.port)
    base = public_config.base_url
    refused = httpx2.post(f"{base}/mcp", json={})
    link = re.search(r'resource_metadata="([^"]+)"', refused.headers["www-authenticate"])[1]
    metadata = httpx2.get(link).raise_for_status().json()
    assert metadata["resource"] == f"{base}/mcp"
    # Behind a host's proxy the Host header is the public name.
    assert httpx2.get(f"{base}/health", headers={"Host": "m.example.com"}).json() == {"ok": True}
