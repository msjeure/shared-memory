import asyncio

import pytest

from shared_memory.store import NotFound, Outdated


async def test_save_then_search(store):
    saved, _ = await store.save("Plays chess twice a week", "fact", "chess", "claude")
    await store.save("Building a weather app", "project", "weather", "grok")
    assert [m["id"] for m in await store.search("chess")] == [saved["id"]]
    assert len(await store.search()) == 2
    assert len(await store.search(category="project")) == 1


async def test_similar_memory_blocks_the_save(store):
    first, _ = await store.save("Plays chess on weekends", "fact")
    saved, similar = await store.save("Plays chess every weekend", "fact")
    assert saved is None and similar[0]["id"] == first["id"]
    saved, _ = await store.save("Plays chess every weekend", "fact", allow_similar=True)
    assert saved


async def test_exact_copy_is_never_saved_twice(store):
    await store.save("Lives in Lisbon", "profile")
    saved, _ = await store.save("Lives in Lisbon", "profile", allow_similar=True)
    assert saved is None


async def test_simultaneous_saves_leave_one_copy(store):
    results = await asyncio.gather(
        *(store.save("Lives in Lisbon", "profile") for _ in range(5))
    )
    assert sum(saved is not None for saved, _ in results) == 1
    assert len(await store.all()) == 1


async def test_update_replaces_and_keeps_history(store):
    old, _ = await store.save("Works at Acme", "profile", "job", "claude")
    new, previous = await store.update(old["id"], "Works at Globex", source="chatgpt")
    assert previous["content"] == "Works at Acme"
    assert (new["category"], new["topic"], new["source"]) == ("profile", "job", "chatgpt")
    assert [m["content"] for m in await store.all()] == ["Works at Globex"]
    assert await store.pool.fetchval("SELECT count(*) FROM memories") == 2


async def test_update_of_an_old_version_names_the_current_one(store):
    first, _ = await store.save("Works at Acme", "profile")
    second, _ = await store.update(first["id"], "Works at Globex")
    with pytest.raises(Outdated) as error:
        await store.update(first["id"], "Works at Initech")
    assert error.value.current["id"] == second["id"]


async def test_delete_erases_every_version(store):
    first, _ = await store.save("Works at Acme", "profile")
    second, _ = await store.update(first["id"], "Works at Globex")
    await store.save("Plays chess", "fact")
    assert await store.delete(second["id"]) == 2
    assert [m["content"] for m in await store.all()] == ["Plays chess"]
    with pytest.raises(NotFound):
        await store.delete(second["id"])
