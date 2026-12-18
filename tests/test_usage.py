"""Mesure des tokens servis (section 18, U1 à U8)."""

import json
import os
import stat
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from mcp.client import Client

from radastra import usage
from radastra.config import ConfigError, load_config, measure_setting
from radastra.server import build_server

SECRET = "zinnia-confidentiel"


@pytest.fixture
def config(tmp_path: Path):
    vault_dir = tmp_path / "coffre"
    (vault_dir / "jardin").mkdir(parents=True)
    (vault_dir / "finances").mkdir()
    (vault_dir / "jardin" / f"{SECRET}.md").write_text(
        f"---\ntitle: {SECRET}\nsummary: {SECRET}\n---\n{'x' * 400}\n", encoding="utf-8"
    )
    (vault_dir / "finances" / "Plan.md").write_text("---\ntitle: Plan\n---\n" + "y" * 4000 + "\n", encoding="utf-8")
    config_file = tmp_path / "Radastra" / "config.toml"
    config_file.parent.mkdir()
    config_file.write_text(
        f'[vault]\npath = "{vault_dir.as_posix()}"\n[remote]\ndomains = ["jardin"]\n', encoding="utf-8"
    )
    return load_config(config_file)


def log_lines(config) -> list[dict]:
    if not config.usage_path.exists():
        return []
    return [json.loads(line) for line in config.usage_path.read_text(encoding="utf-8").splitlines()]


async def call_all(server) -> None:
    async with Client(server) as client:
        await client.call_tool("memory_list", {})
        await client.call_tool("memory_read", {"path": f"jardin/{SECRET}.md"})
        await client.call_tool("memory_search", {"query": SECRET})


def test_estimation() -> None:
    assert [usage.estimate_tokens("x" * n) for n in (0, 1, 4, 5, 400)] == [0, 1, 1, 2, 100]


@pytest.mark.anyio
async def test_une_ligne_par_appel_sans_contenu(config) -> None:
    """U1 : une ligne par appel ; ni contenu, ni chemin, ni titre, ni texte cherché."""
    await call_all(build_server(config))
    lines = log_lines(config)
    assert [line["tool"] for line in lines] == ["memory_list", "memory_read", "memory_search"]
    assert all(set(line) == {"time", "tool", "mode", "chars", "tokens"} for line in lines)
    assert all(line["mode"] == "stdio" for line in lines)
    assert all(line["tokens"] == usage.estimate_tokens("x" * line["chars"]) for line in lines)
    assert SECRET not in config.usage_path.read_text(encoding="utf-8")
    assert lines[1]["chars"] > 400  # la note lue a bien été comptée


@pytest.mark.anyio
async def test_mode_http_et_memory_write(config) -> None:
    """U1 : le mode est noté ; memory_write compte aussi (réponse courte)."""
    async with Client(build_server(config, proposals=True)) as client:
        await client.call_tool("memory_write", {"title": "Essai", "summary": "r", "body": SECRET})
    (line,) = log_lines(config)
    assert line["tool"] == "memory_write" and line["mode"] == "http"
    assert SECRET not in config.usage_path.read_text(encoding="utf-8")


def test_emplacement_a_cote_de_la_config(config, tmp_path: Path) -> None:
    """U2."""
    assert config.usage_path == tmp_path / "Radastra" / "usage.jsonl"


@pytest.mark.anyio
async def test_mesure_coupee(config) -> None:
    """U3."""
    off = replace(config, usage_path=None)
    await call_all(build_server(off))
    assert not config.usage_path.exists()


def test_reglage_coupe_dans_le_fichier(tmp_path: Path) -> None:
    """U3 : [measure] enabled = false → aucun chemin de journal."""
    vault_dir = tmp_path / "coffre"
    vault_dir.mkdir()
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        f'[vault]\npath = "{vault_dir.as_posix()}"\n[measure]\nenabled = false\n', encoding="utf-8"
    )
    assert load_config(config_file).usage_path is None


@pytest.mark.anyio
async def test_journal_impossible_a_ecrire(config) -> None:
    """U4 : l'outil répond quand même."""
    blocked = replace(config, usage_path=config.usage_path.parent / "absent" / "usage.jsonl")
    async with Client(build_server(blocked)) as client:
        result = await client.call_tool("memory_read", {"path": f"jardin/{SECRET}.md"})
    assert "x" * 100 in result.content[0].text


@pytest.mark.anyio
async def test_journal_en_lecture_seule(config) -> None:
    """U4 : fichier en lecture seule."""
    config.usage_path.write_text("", encoding="utf-8")
    os.chmod(config.usage_path, stat.S_IREAD)
    try:
        async with Client(build_server(config)) as client:
            result = await client.call_tool("memory_list", {})
        assert SECRET in result.content[0].text
    finally:
        os.chmod(config.usage_path, stat.S_IREAD | stat.S_IWRITE)


@pytest.mark.parametrize("value", ["true", 1, 0, None, []])
def test_reglage_refuse(value) -> None:
    """U5."""
    with pytest.raises(ConfigError):
        measure_setting({"measure": {"enabled": value}})


def test_reglage_par_defaut() -> None:
    assert measure_setting({}) is True
    assert measure_setting({"measure": {"enabled": False}}) is False


def write_log(config, entries: list) -> None:
    config.usage_path.write_text(
        "\n".join(e if isinstance(e, str) else json.dumps(e) for e in entries) + "\n", encoding="utf-8"
    )


def entry(day: str, tool: str, tokens: int, mode: str = "stdio") -> dict:
    return {"time": f"{day}T10:00:00+01:00", "tool": tool, "mode": mode, "chars": tokens * 4, "tokens": tokens}


def test_rapport(config) -> None:
    """U6 : par outil, par jour, coût du coffre en local et à distance, « estimation »."""
    write_log(
        config,
        [
            entry("2026-12-03", "memory_list", 100),
            entry("2026-12-03", "memory_list", 300),
            entry("2026-12-02", "memory_read", 50, mode="http"),
            entry("2026-11-01", "memory_search", 7),  # hors des 7 jours, mais compté par outil
        ],
    )
    text = report_fr(config, date(2026, 12, 3))
    assert "estimation" in text
    assert "memory_list (stdio) : 2 appels, 400 tokens, moyenne 200 par appel" in text
    assert "memory_read (http) : 1 appels, 50 tokens" in text
    assert "memory_search (stdio) : 1 appels, 7 tokens" in text
    assert "2026-12-03 : 2 appels, 400 tokens" in text
    assert "2026-12-02 : 1 appels, 50 tokens" in text
    assert "2026-11-27 : 0 appels, 0 tokens" in text
    assert "2026-11-26" not in text
    local = usage.vault_tokens(config)
    remote = usage.vault_tokens(replace(config, visible_domains=config.remote_domains))
    assert remote < local  # « finances » n'est pas visible à distance
    assert f"environ {local} tokens en local, {remote} à distance" in text


def test_lignes_illisibles(config) -> None:
    """U7."""
    write_log(
        config,
        [
            entry("2026-12-03", "memory_list", 10),
            "pas du json",
            json.dumps({"time": "hier", "tool": "x", "mode": "stdio", "tokens": 1}),
            json.dumps({"time": "2026-12-03T10:00:00", "tool": "x", "mode": "autre", "tokens": 1}),
            json.dumps({"time": "2026-12-03T10:00:00", "tool": "x", "mode": "stdio", "tokens": -5}),
            json.dumps({"time": "2026-12-03T10:00:00", "tool": "x", "mode": "stdio", "tokens": True}),
            json.dumps(["liste"]),
        ],
    )
    text = report_fr(config, date(2026, 12, 3))
    assert "memory_list (stdio) : 1 appels" in text
    assert "ignorées dans le journal : 6" in text


def test_journal_absent(config) -> None:
    """U8 : message « aucune mesure », coût du coffre affiché quand même."""
    text = report_fr(config, date(2026, 12, 3))
    assert "Aucune mesure" in text
    assert "Lire tout le coffre" in text


def report_fr(config, today: date) -> str:
    from radastra.i18n import set_language

    set_language("fr")
    return usage.report(config, today)


def test_heure_enregistree(config) -> None:
    now = datetime(2026, 12, 3, 9, 30, tzinfo=timezone.utc)
    usage.record(config, "memory_list", "stdio", "abcd", now=now)
    (line,) = log_lines(config)
    assert line == {"time": "2026-12-03T09:30:00+00:00", "tool": "memory_list", "mode": "stdio", "chars": 4, "tokens": 1}
