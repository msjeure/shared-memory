import os
import socket
import threading
import time

import asyncpg
import pytest
import uvicorn

from shared_memory.config import Config
from shared_memory.store import MemoryStore

DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/shared_memory_test"
)


@pytest.fixture
async def database_url():
    """An empty test database. Never point TEST_DATABASE_URL at real data."""
    conn = await asyncpg.connect(DATABASE_URL)
    name = await conn.fetchval("SELECT current_database()")
    assert "test" in name, f"Refusing to wipe {name!r}: the name must contain 'test'"
    await conn.execute("DROP TABLE IF EXISTS memories, oauth_state")
    await conn.close()
    return DATABASE_URL


@pytest.fixture
async def store(database_url):
    store = await MemoryStore.connect(database_url)
    yield store
    await store.close()


@pytest.fixture
def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def serve():
    """Run an app for real, on a port, in a background thread."""
    running = []

    def start(app, port):
        server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        deadline = time.time() + 15
        while not server.started:
            assert thread.is_alive() and time.time() < deadline, "server did not start"
            time.sleep(0.05)
        running.append((server, thread))

        def stop():
            server.should_exit = True
            thread.join(10)

        return stop

    yield start
    for server, thread in running:
        server.should_exit = True
        thread.join(10)


@pytest.fixture
def local_config(database_url, free_port):
    return Config(database_url=database_url, no_auth=True, port=free_port)


@pytest.fixture
def public_config(database_url, free_port):
    return Config(
        database_url=database_url,
        base_url=f"http://127.0.0.1:{free_port}",
        github_client_id="test-client",
        github_client_secret="test-secret",
        owner_login="Owner",
        signing_key="k" * 64,
        port=free_port,
    )
