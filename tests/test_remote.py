"""Domaines visibles à distance : réglage [remote] et filtre du mode HTTP (V1 à V9)."""

from dataclasses import replace
from pathlib import Path

import pytest

from radastra import vault
from radastra.config import Config, ConfigError, remote_settings

FORBIDDEN = {"_systeme", "_a_valider", ".git", ".obsidian"}


@pytest.fixture
def full(tmp_path: Path) -> Config:
    """Un coffre à trois domaines, une note système et une note à la racine."""
    notes = {
        "carnet-voyage/Boutures.md": "boutures de pothos",
        "finances/Plan.md": "plan pothos secret",
        "cuisine/Pain.md": "pain au levain",
        "_systeme/reveil.md": "liste de tous les domaines",
        "Radastra.md": "note sans dossier pothos",
    }
    for relative, body in notes.items():
        path = tmp_path.joinpath(*relative.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"---\ntitle: {path.stem}\n---\n{body}\n", encoding="utf-8")
    return Config(vault_path=tmp_path.resolve())


def remote(config: Config, *domains: str) -> Config:
    """La configuration telle que main() la prépare en mode HTTP."""
    return replace(config, visible_domains=frozenset(domains))


def paths(config: Config) -> list[str]:
    return [note.path for note in vault.list_notes(config)]


def test_stdio_sert_tout(full: Config) -> None:
    """V1 : sans filtre, rien ne change."""
    assert len(paths(full)) == 5


def test_aucun_domaine_par_defaut(full: Config) -> None:
    """V2 : liste vide = rien servi."""
    config = remote(full)
    assert paths(config) == []
    with pytest.raises(vault.NoteNotFound):
        vault.read_note(config, "carnet-voyage/Boutures.md")


def test_seul_le_domaine_visible(full: Config) -> None:
    """V3 : sommaire et recherche limités au domaine listé."""
    config = remote(full, "carnet-voyage")
    assert paths(config) == ["carnet-voyage/Boutures.md"]
    assert [hit.path for hit in vault.search_notes(config, "pothos")] == ["carnet-voyage/Boutures.md"]
    assert "pothos" in vault.read_note(config, "carnet-voyage/Boutures.md")


@pytest.mark.parametrize(
    "path",
    [
        "finances/Plan.md",  # V4 : autre domaine
        "_systeme/reveil.md",  # V4 : dossier système
        "Radastra.md",  # V5 : note à la racine
        "carnet-voyage/../finances/Plan.md",  # V6 : remontée de dossier
        "finances/Absente.md",  # V4 : même réponse qu'une note absente
    ],
)
def test_lecture_refusee_comme_absente(full: Config, path: str) -> None:
    with pytest.raises(vault.NoteNotFound):
        vault.read_note(remote(full, "carnet-voyage"), path)


def test_lien_symbolique_vers_un_autre_domaine(full: Config) -> None:
    """V6 : le chemin réel compte, pas celui du lien."""
    link = full.vault_path / "carnet-voyage" / "Raccourci.md"
    try:
        link.symlink_to(full.vault_path / "finances" / "Plan.md")
    except OSError:
        pytest.skip("création de liens symboliques non autorisée sur ce système")
    assert not vault.is_allowed(remote(full, "carnet-voyage"), link)


def test_casse_ignoree(full: Config) -> None:
    """V7 : « Carnet-Voyage » dans le réglage désigne le dossier « carnet-voyage »."""
    assert paths(remote(full, "Carnet-Voyage")) == ["carnet-voyage/Boutures.md"]


def test_reglage_lu() -> None:
    assert remote_settings({}, FORBIDDEN) == frozenset()
    assert remote_settings({"domains": ["carnet-voyage", "jardinage"]}, FORBIDDEN) == {
        "carnet-voyage",
        "jardinage",
    }


@pytest.mark.parametrize("domain", ["_systeme", "_A_VALIDER", ".git", ".Obsidian"])
def test_dossier_interdit_refuse(domain: str) -> None:
    """V8 : jamais servis à distance, quelle que soit la casse."""
    with pytest.raises(ConfigError):
        remote_settings({"domains": ["carnet-voyage", domain]}, FORBIDDEN)


@pytest.mark.parametrize("domains", ["carnet-voyage", 3, ["carnet-voyage", 3], [""], {"a": 1}])
def test_reglage_mal_forme(domains) -> None:
    """V9 : une liste de noms, rien d'autre."""
    with pytest.raises(ConfigError):
        remote_settings({"domains": domains}, FORBIDDEN)
