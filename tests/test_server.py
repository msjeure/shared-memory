"""Talk to a running server the way an assistant does."""

import httpx2
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from shared_memory.server import create_app


@pytest.fixture
def url(local_config, serve):
    serve(create_app(local_config), local_config.port)
    return f"http://127.0.0.1:{local_config.port}/mcp"


async def test_tools_say_whether_they_change_anything(url):
    async with Client(url) as client:
        tools = {t.name: t for t in await client.list_tools()}
    hints = {
        n: (t.annotations.read_only_hint, t.annotations.destructive_hint)
        for n, t in tools.items()
    }
    assert set(hints) == {
        "get_profile", "search_memory", "save_memory", "update_memory", "delete_memory"
    }
    assert hints["get_profile"][0] and hints["search_memory"][0]
    assert hints["delete_memory"] == (False, True)


async def test_whole_life_of_a_memory(url):
    async with Client(url) as one:
        saved = (await one.call_tool(
            "save_memory", {"content": "喜欢简短的回答", "category": "preference"}
        )).data
        await one.call_tool(
            "save_memory",
            {"content": "Building a weather app", "category": "project", "topic": "Weather"},
        )
        assert saved["saved"] and saved["memory"]["source"] == "local"

    # A different assistant, connecting separately, sees the same thing.
    async with Client(url) as two:
        profile = (await two.call_tool("get_profile")).data
        assert [m["content"] for m in profile["memories"]] == ["喜欢简短的回答"]
        assert profile["other_topics"] == {"Weather": 1}
        found = (await two.call_tool("search_memory", {"query": "简短"})).data
        memory_id = found["memories"][0]["id"]
        updated = (await two.call_tool(
            "update_memory", {"id": memory_id, "content": "喜欢详细的回答"}
        )).data
        with pytest.raises(ToolError, match=updated["memory"]["id"]):
            await two.call_tool("update_memory", {"id": memory_id, "content": "x"})
        gone = (await two.call_tool("delete_memory", {"id": updated["memory"]["id"]})).data
        assert gone == {"deleted": True, "versions_erased": 2}


async def test_bad_input_is_refused(url):
    async with Client(url) as client:
        with pytest.raises(ToolError, match="payment card"):
            await client.call_tool(
                "save_memory", {"content": "card 4242424242424242", "category": "fact"}
            )
        with pytest.raises(ToolError):
            await client.call_tool("save_memory", {"content": "x", "category": "nonsense"})
        with pytest.raises(ToolError, match="No memory has the id"):
            await client.call_tool("delete_memory", {"id": "m_missing"})


def test_a_web_page_cannot_reach_the_login_free_server(url):
    response = httpx2.post(url, headers={"Host": "evil.example"}, json={})
    assert response.status_code in (400, 403, 421)
