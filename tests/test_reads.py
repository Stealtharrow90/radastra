"""Lectures récentes, côté serveur (section 22, E37)."""

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from mcp.client import Client

from radastra import reads
from radastra.config import ConfigError, load_config, recent_reads_setting
from radastra.server import build_server

SECRET = "zinnia-confidentiel"
NOW = datetime(2026, 12, 8, 16, 0, tzinfo=timezone(timedelta(hours=1)))


@pytest.fixture
def config(tmp_path: Path):
    vault_dir = tmp_path / "coffre"
    (vault_dir / "jardin").mkdir(parents=True)
    (vault_dir / "jardin" / "Néons.md").write_text(
        f"---\ntitle: Néons\nsummary: {SECRET}\n---\n{SECRET} [[Bac]]\n", encoding="utf-8"
    )
    (vault_dir / "jardin" / "Bac.md").write_text("---\ntitle: Bac\n---\nLe bac.\n", encoding="utf-8")
    config_file = tmp_path / "Radastra" / "config.toml"
    config_file.parent.mkdir()
    config_file.write_text(
        f'[vault]\npath = "{vault_dir.as_posix()}"\n[remote]\ndomains = ["jardin"]\n', encoding="utf-8"
    )
    return load_config(config_file)


def stored(config) -> list[dict]:
    if not config.reads_path.exists():
        return []
    return json.loads(config.reads_path.read_text(encoding="utf-8"))["reads"]


def test_emplacement_et_reglage(config, tmp_path: Path) -> None:
    """E37 : à côté de la configuration ; vrai par défaut ; un réglage non booléen est refusé."""
    assert config.reads_path == tmp_path / "Radastra" / "lectures-recentes.json"
    assert recent_reads_setting({}) is True
    assert recent_reads_setting({"measure": {"recent_reads": False}}) is False
    with pytest.raises(ConfigError):
        recent_reads_setting({"measure": {"recent_reads": "non"}})


@pytest.mark.anyio
async def test_lecture_notee_sans_contenu(config) -> None:
    """E37 : memory_read et memory_neighbors notent la note ; list et search ne notent rien."""
    async with Client(build_server(config)) as client:
        await client.call_tool("memory_list", {})
        await client.call_tool("memory_search", {"query": SECRET})
        assert stored(config) == []
        await client.call_tool("memory_read", {"path": "jardin/Néons.md"})
        await client.call_tool("memory_neighbors", {"path": "jardin/Bac.md"})
    lines = stored(config)
    assert [line["path"] for line in lines] == ["jardin/Néons.md", "jardin/Bac.md"]
    assert all(set(line) == {"time", "path", "mode", "tokens"} for line in lines)
    assert all(line["mode"] == "stdio" for line in lines)
    assert lines[0]["tokens"] > 0
    assert SECRET not in config.reads_path.read_text(encoding="utf-8")  # ni texte, ni recherche
    usage_text = config.usage_path.read_text(encoding="utf-8")
    assert "Néons" not in usage_text and "Bac" not in usage_text  # U1 intact


@pytest.mark.anyio
async def test_note_introuvable_rien_de_note(config) -> None:
    """E37 : une note absente n'allume rien."""
    async with Client(build_server(config)) as client:
        await client.call_tool("memory_read", {"path": "jardin/Absente.md"})
        await client.call_tool("memory_neighbors", {"path": "jardin/Absente.md"})
    assert stored(config) == []


@pytest.mark.anyio
async def test_mode_http(config) -> None:
    """E37 : les lectures depuis claude.ai sont notées « http »."""
    async with Client(build_server(config, proposals=True)) as client:
        await client.call_tool("memory_read", {"path": "jardin/Néons.md"})
    assert [line["mode"] for line in stored(config)] == ["http"]


def test_deux_heures_seulement(config) -> None:
    """E37 : chaque écriture efface les lectures de plus de 2 heures."""
    reads.record(config, "jardin/Vieille.md", "stdio", 5, now=NOW - timedelta(hours=2, minutes=1))
    reads.record(config, "jardin/Recente.md", "stdio", 5, now=NOW - timedelta(minutes=30))
    reads.record(config, "jardin/Neons.md", "stdio", 5, now=NOW)
    assert [line["path"] for line in stored(config)] == ["jardin/Recente.md", "jardin/Neons.md"]
    later = reads.recent(config, now=NOW + timedelta(minutes=100))
    assert [item["path"] for item in later["items"]] == ["jardin/Neons.md"]  # la plus vieille a passé 2 h


def test_plus_recentes_d_abord_et_plafond(config) -> None:
    """E37 : au plus 500 lectures ; la fenêtre les reçoit des plus récentes aux plus anciennes."""
    for i in range(reads.MAX_ENTRIES + 20):
        reads.record(config, f"jardin/N{i}.md", "stdio", 1, now=NOW - timedelta(seconds=reads.MAX_ENTRIES + 20 - i))
    assert len(stored(config)) == reads.MAX_ENTRIES
    items = reads.recent(config, now=NOW)["items"]
    assert items[0]["path"] == f"jardin/N{reads.MAX_ENTRIES + 19}.md"
    assert items[-1]["path"] == "jardin/N20.md"


def test_fichier_illisible_ou_douteux(config) -> None:
    """E37 : fichier cassé ou lignes douteuses ignorés, jamais de plantage ; l'écriture repart propre."""
    config.reads_path.write_text("{pas du json", encoding="utf-8")
    assert reads.recent(config, now=NOW)["items"] == []
    bad = [
        {"time": NOW.isoformat(), "path": "", "mode": "stdio", "tokens": 1},
        {"time": NOW.isoformat(), "path": "a.md", "mode": "autre", "tokens": 1},
        {"time": NOW.isoformat(), "path": "a.md", "mode": "stdio", "tokens": True},
        {"time": NOW.isoformat(), "path": "a.md", "mode": "stdio", "tokens": -1},
        {"time": "2026-12-08T16:00:00", "path": "a.md", "mode": "stdio", "tokens": 1},  # sans fuseau
        {"time": (NOW + timedelta(hours=1)).isoformat(), "path": "a.md", "mode": "stdio", "tokens": 1},
        {"time": NOW.isoformat(), "path": "x" * (reads.MAX_PATH + 1), "mode": "stdio", "tokens": 1},
        "pas un objet",
    ]
    config.reads_path.write_text(json.dumps({"version": 1, "reads": bad}), encoding="utf-8")
    assert reads.recent(config, now=NOW)["items"] == []
    reads.record(config, "jardin/Neons.md", "stdio", 3, now=NOW)
    assert [line["path"] for line in stored(config)] == ["jardin/Neons.md"]


@pytest.mark.anyio
async def test_impossible_a_ecrire(config) -> None:
    """E37 : fichier impossible à écrire (ici un dossier) : l'outil répond normalement."""
    config.reads_path.mkdir()
    async with Client(build_server(config)) as client:
        result = await client.call_tool("memory_read", {"path": "jardin/Néons.md"})
    assert SECRET in result.content[0].text
    assert list(config.reads_path.parent.glob("*.tmp")) == []  # aucun reste de fichier temporaire


@pytest.mark.anyio
async def test_coupe_rien_n_est_ecrit(config) -> None:
    """E37 : [measure] recent_reads = false : aucun fichier."""
    off = replace(config, reads_path=None)
    async with Client(build_server(off)) as client:
        result = await client.call_tool("memory_read", {"path": "jardin/Néons.md"})
        neighbors = await client.call_tool("memory_neighbors", {"path": "jardin/Bac.md"})
    assert SECRET in result.content[0].text and not result.is_error  # l'outil répond normalement
    assert not neighbors.is_error
    assert not (config.reads_path.parent / "lectures-recentes.json").exists()
    assert reads.recent(off) == {"enabled": False, "items": [], "window_minutes": 120}


def test_reglage_dans_la_configuration(tmp_path: Path, config) -> None:
    """E37 : recent_reads = false dans le fichier : reads_path vide ; valeur invalide : refusée."""
    config_file = tmp_path / "Radastra" / "config.toml"
    base = config_file.read_text(encoding="utf-8")
    config_file.write_text(base + "[measure]\nrecent_reads = false\n", encoding="utf-8")
    assert load_config(config_file).reads_path is None
    config_file.write_text(base + "[measure]\nrecent_reads = 1\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(config_file)
