"""Reading and writing memories in Postgres."""

from __future__ import annotations

import secrets
from importlib.resources import files
from typing import Any

import asyncpg

from .text import rank, similarity

SIMILAR = 0.6


class NotFound(LookupError):
    pass


class Outdated(RuntimeError):
    """The id belongs to an old version of a memory."""

    def __init__(self, current: dict[str, Any]):
        super().__init__(f"This memory was already updated. Its current id is {current['id']}.")
        self.current = current


def _new_id() -> str:
    return "m_" + secrets.token_hex(5)


def _document(row: asyncpg.Record) -> str:
    return f"{row['content']} {row['topic']} {row['category']}"


def _public(row: asyncpg.Record) -> dict[str, Any]:
    return {
        "id": row["id"],
        "content": row["content"],
        "category": row["category"],
        "topic": row["topic"],
        "source": row["source"],
        "saved_at": row["created_at"].isoformat(timespec="seconds"),
    }


class MemoryStore:
    def __init__(self, pool: asyncpg.Pool):
        self.pool = pool

    @classmethod
    async def connect(cls, database_url: str) -> MemoryStore:
        pool = await asyncpg.create_pool(database_url, min_size=1, max_size=5)
        await pool.execute(files(__package__).joinpath("schema.sql").read_text())
        return cls(pool)

    async def close(self) -> None:
        await self.pool.close()

    async def _active(self, conn: Any = None) -> list[asyncpg.Record]:
        return await (conn or self.pool).fetch(
            "SELECT * FROM memories WHERE active ORDER BY created_at DESC, id"
        )

    async def all(self) -> list[dict[str, Any]]:
        return [_public(r) for r in await self._active()]

    async def search(
        self, query: str = "", category: str | None = None, limit: int = 10
    ) -> list[dict[str, Any]]:
        """Best matches first. An empty query returns the newest memories."""
        rows = [r for r in await self._active() if category in (None, r["category"])]
        if query.strip():
            rows = [rows[i] for i, _ in rank(query, [_document(r) for r in rows])]
        return [_public(r) for r in rows[:limit]]

    async def save(
        self,
        content: str,
        category: str,
        topic: str = "",
        source: str = "unknown",
        allow_similar: bool = False,
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        """Return (saved, similar). When similar memories block the save, saved is None."""
        async with self.pool.acquire() as conn, conn.transaction():
            # Two assistants saving the same thing at once must not both succeed.
            await conn.execute("LOCK TABLE memories IN SHARE ROW EXCLUSIVE MODE")
            scored = [(similarity(content, r["content"]), r) for r in await self._active(conn)]
            similar = sorted((s for s in scored if s[0] >= SIMILAR), key=lambda s: -s[0])
            exact = any(r["content"] == content for _, r in similar)
            if similar and (exact or not allow_similar):
                return None, [_public(r) for _, r in similar[:5]]
            new_id = _new_id()
            row = await conn.fetchrow(
                "INSERT INTO memories (id, lineage_id, content, category, topic, source) "
                "VALUES ($1, $1, $2, $3, $4, $5) RETURNING *",
                new_id, content, category, topic, source,
            )
        return _public(row), []

    async def update(
        self,
        memory_id: str,
        content: str,
        category: str | None = None,
        topic: str | None = None,
        source: str = "unknown",
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Replace a memory with a new version. Return (new, old)."""
        async with self.pool.acquire() as conn, conn.transaction():
            await conn.execute("LOCK TABLE memories IN SHARE ROW EXCLUSIVE MODE")
            old = await conn.fetchrow("SELECT * FROM memories WHERE id = $1", memory_id)
            if old is None:
                raise NotFound(memory_id)
            if not old["active"]:
                current = await conn.fetchrow(
                    "SELECT * FROM memories WHERE lineage_id = $1 AND active", old["lineage_id"]
                )
                raise Outdated(_public(current))
            await conn.execute("UPDATE memories SET active = false WHERE id = $1", memory_id)
            new = await conn.fetchrow(
                "INSERT INTO memories (id, lineage_id, supersedes, content, category, topic, source) "
                "VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING *",
                _new_id(), old["lineage_id"], old["id"], content,
                category or old["category"],
                old["topic"] if topic is None else topic,
                source,
            )
        return _public(new), _public(old)

    async def delete(self, memory_id: str) -> int:
        """Erase a memory and all its earlier versions. Return how many rows went."""
        async with self.pool.acquire() as conn, conn.transaction():
            await conn.execute("LOCK TABLE memories IN SHARE ROW EXCLUSIVE MODE")
            rows = await conn.fetch(
                "DELETE FROM memories WHERE lineage_id = "
                "(SELECT lineage_id FROM memories WHERE id = $1) RETURNING id",
                memory_id,
            )
        if not rows:
            raise NotFound(memory_id)
        return len(rows)
