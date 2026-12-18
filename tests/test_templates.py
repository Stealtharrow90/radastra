"""Dossier des modèles d'Obsidian (section 15, M1 à M5)."""

from dataclasses import replace
from pathlib import Path

import pytest

from radastra import vault
from radastra.config import Config, ConfigError, templates_settings

NOTES = {
    "_systeme/reveil.md": "réveil zinnia",
    "_systeme/modeles/note.md": "modèle zinnia {{title}}",
    "_systeme/modeles/projets/projet.md": "sous-modèle zinnia",
    "atelier/modeles/Support.md": "modèle 3D zinnia",
}


@pytest.fixture
def config(tmp_path: Path) -> Config:
    for relative, body in NOTES.items():
        path = tmp_path.joinpath(*relative.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"---\ntitle: {path.stem}\n---\n{body}\n", encoding="utf-8")
    return Config(vault_path=tmp_path.resolve())


def listed(config: Config) -> set[str]:
    return {note.path for note in vault.list_notes(config)}


def found(config: Config) -> set[str]:
    return {hit.path for hit in vault.search_notes(config, "zinnia")}


def test_modeles_invisibles(config: Config) -> None:
    """M1 : ni sommaire, ni recherche, ni lecture ; sous-dossiers compris."""
    expected = {"_systeme/reveil.md", "atelier/modeles/Support.md"}
    assert listed(config) == expected
    assert found(config) == expected
    for path in ("_systeme/modeles/note.md", "_systeme/modeles/projets/projet.md"):
        with pytest.raises(vault.NoteNotFound):
            vault.read_note(config, path)


def test_meme_nom_ailleurs(config: Config) -> None:
    """M2 : un « modeles » rangé dans un domaine reste servi."""
    assert "modèle 3D" in vault.read_note(config, "atelier/modeles/Support.md")


def test_casse_differente(config: Config) -> None:
    """M3 : réglage écrit avec d'autres majuscules que le dossier."""
    config = replace(config, templates_folder=("_Systeme", "MODELES"))
    assert "_systeme/modeles/note.md" not in listed(config)
    with pytest.raises(vault.NoteNotFound):
        vault.read_note(config, "_SYSTEME/Modeles/note.md")


@pytest.mark.parametrize(
    "value",
    [42, ["_systeme", "modeles"], "/modeles", "C:/modeles", "C:modeles", "../modeles",
     "_systeme/../finances", "./modeles", "_systeme//modeles", "_systeme/modeles/"],
)
def test_reglage_refuse(value) -> None:
    """M4."""
    with pytest.raises(ConfigError):
        templates_settings({"templates_folder": value})


@pytest.mark.parametrize(
    ("value", "parts"),
    [
        ("_systeme/modeles", ("_systeme", "modeles")),
        ("_systeme\\modeles", ("_systeme", "modeles")),
        ("Modèles", ("Modèles",)),
    ],
)
def test_reglage_accepte(value: str, parts: tuple[str, ...]) -> None:
    assert templates_settings({"templates_folder": value}) == parts


def test_valeur_par_defaut() -> None:
    assert templates_settings({}) == ("_systeme", "modeles")


def test_aucun_dossier(config: Config) -> None:
    """M5 : chaîne vide → le modèle redevient une note comme les autres."""
    assert templates_settings({"templates_folder": ""}) == ()
    config = replace(config, templates_folder=())
    assert "_systeme/modeles/note.md" in listed(config)
