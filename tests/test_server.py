"""Test de bout en bout : un vrai client MCP parle au serveur, en mémoire."""

from pathlib import Path

import pytest
from mcp.client import Client

from radastra.config import Config
from radastra.server import build_server


@pytest.fixture
def server(tmp_path: Path):
    note = tmp_path / "cuisine" / "Pain.md"
    note.parent.mkdir()
    note.write_text("---\ntitle: Pain\n---\nfarine et levain\n", encoding="utf-8")
    return build_server(Config(vault_path=tmp_path.resolve()))


async def _call(server, tool: str, **arguments) -> str:
    async with Client(server) as client:
        result = await client.call_tool(tool, arguments)
        return result.content[0].text


@pytest.mark.anyio
async def test_quatre_outils_en_lecture_et_deux_pour_proposer(server) -> None:
    async with Client(server) as client:
        tools = (await client.list_tools()).tools
    assert sorted(t.name for t in tools) == ["memory_list", "memory_neighbors", "memory_read", "memory_search",
                                             "memory_update", "memory_write"]
    assert all(t.annotations.read_only_hint == (t.name not in ("memory_update", "memory_write")) for t in tools)
    assert not any(t.annotations.destructive_hint for t in tools)


@pytest.mark.anyio
async def test_outils(server) -> None:
    assert (await _call(server, "memory_list")).startswith("cuisine/Pain.md | Pain")
    assert "levain" in await _call(server, "memory_read", path="cuisine/Pain.md")
    assert "farine et levain" in await _call(server, "memory_search", query="LEVAIN")
    assert "../x.md" in await _call(server, "memory_read", path="../x.md")


@pytest.mark.anyio
async def test_lecture_commence_par_la_source(server) -> None:
    """Le chemin arrive avec le contenu, pour que Claude puisse le citer."""
    text = await _call(server, "memory_read", path="cuisine/Pain.md")
    assert text.splitlines()[0].startswith("Source: cuisine/Pain.md")
