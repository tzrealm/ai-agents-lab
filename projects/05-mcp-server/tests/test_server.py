"""Offline tests: call tool functions directly, then talk to the server
in-process through the SDK's `Client` (no subprocess, no network)."""

import json

import pytest
from mcp import Client, MCPError
from mcp.server.mcpserver.exceptions import ToolError

import server


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("NOTES_DIR", str(tmp_path))
    return tmp_path


# --- plain function tests -------------------------------------------------


def test_add_and_search_notes(sandbox):
    first = server.add_note("MCP transports", "stdio and Streamable HTTP", ["MCP", " spec "])
    server.add_note("LangGraph", "StateGraph with reducers")
    assert first["id"] == 1
    assert first["tags"] == ["mcp", "spec"]
    hits = server.search_notes("streamable http")
    assert [h["title"] for h in hits] == ["MCP transports"]
    assert (sandbox / "notes.json").exists()


def test_add_note_validates_input():
    with pytest.raises(ToolError, match="must not be empty"):
        server.add_note("   ", "body")
    with pytest.raises(ToolError, match="too long"):
        server.add_note("t", "x" * (server.MAX_BODY_CHARS + 1))


def test_delete_note():
    server.add_note("a", "b")
    assert server.delete_note(1) == "Deleted note 1."
    assert server.delete_note(1) == "No note with id 1."
    assert server.list_notes() == []


def test_text_stats():
    stats = server.text_stats("Hello world. How are you?\nFine!")
    assert stats["words"] == 6
    assert stats["sentences"] == 3
    assert stats["lines"] == 2


@pytest.mark.parametrize(
    ("value", "src", "dst", "expected"),
    [
        (1, "km", "m", 1000.0),
        (1, "mi", "km", 1.609344),
        (1, "lb", "kg", 0.453592),
        (100, "C", "F", 212.0),
        (0, "k", "c", -273.15),
    ],
)
def test_convert_units(value, src, dst, expected):
    assert server.convert_units(value, src, dst) == pytest.approx(expected)


def test_convert_units_rejects_mixed_dimensions():
    with pytest.raises(ToolError, match="Cannot convert"):
        server.convert_units(1, "kg", "m")


# --- protocol tests via an in-process client ------------------------------
# anyio (a dependency of mcp) ships a pytest plugin; run async tests on asyncio.


@pytest.fixture
def anyio_backend():
    return "asyncio"



# #region client
@pytest.mark.anyio
async def test_client_lists_and_calls_tools():
    async with Client(server.mcp) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
        assert {"add_note", "search_notes", "text_stats", "convert_units"} <= set(tools)
        assert tools["delete_note"].annotations.destructive_hint is True
        assert "value" in tools["convert_units"].input_schema["properties"]

        result = await client.call_tool("convert_units", {"value": 2, "from_unit": "ft", "to_unit": "in"})
        assert not result.is_error
        assert result.structured_content == {"result": 24.0}

        stats = await client.call_tool("text_stats", {"text": "One two three."})
        assert stats.structured_content["words"] == 3
        assert tools["text_stats"].output_schema is not None

        bad = await client.call_tool("convert_units", {"value": 1, "from_unit": "kg", "to_unit": "m"})
        assert bad.is_error  # tool errors come back as results, not exceptions
        assert "Cannot convert 'kg' to 'm'" in bad.content[0].text  # the model sees why
# #endregion client


@pytest.mark.anyio
async def test_client_reads_resource_and_prompt():
    server.add_note("Skills", "progressive disclosure")
    async with Client(server.mcp) as client:
        res = await client.read_resource("notes://all")
        notes = json.loads(res.contents[0].text)
        assert notes[0]["title"] == "Skills"

        one = await client.read_resource("notes://1")
        assert json.loads(one.contents[0].text)["body"] == "progressive disclosure"

        prompt = await client.get_prompt("review_notes", {"topic": "skills"})
        assert "skills" in prompt.messages[0].content.text


@pytest.mark.anyio
async def test_client_sees_validation_and_not_found_messages():
    async with Client(server.mcp) as client:
        empty = await client.call_tool("add_note", {"title": " ", "body": "b"})
        assert empty.is_error
        assert "title must not be empty" in empty.content[0].text

        # Resources have no is_error result: a failed read is a protocol error.
        with pytest.raises(MCPError, match="No note with id 99"):
            await client.read_resource("notes://99")
