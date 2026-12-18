"""Tests du garde-fou de chemins (vault.is_allowed) sur un mini-coffre temporaire."""

from pathlib import Path

import pytest

from radastra.config import ALWAYS_EXCLUDED, Config
from radastra.vault import is_allowed, iter_notes


@pytest.fixture
def vault(tmp_path: Path) -> Config:
    root = tmp_path / "coffre"
    for relative in [
        "cuisine/Recette.md",
        "_systeme/reveil.md",
        ".obsidian/workspace.md",
        ".git/notes.md",
        ".trash/Vieille note.md",
    ]:
        file = root / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("# test\n", encoding="utf-8")
    # Un fichier hors du coffre, à côté de lui.
    (tmp_path / "prive.md").write_text("secret\n", encoding="utf-8")
    return Config(vault_path=root.resolve(), excluded=ALWAYS_EXCLUDED | {".trash"})


def test_note_normale_autorisee(vault: Config) -> None:
    assert is_allowed(vault, vault.vault_path / "cuisine" / "Recette.md")


def test_dossier_systeme_autorise(vault: Config) -> None:
    assert is_allowed(vault, vault.vault_path / "_systeme" / "reveil.md")


def test_sortie_par_points_refusee(vault: Config) -> None:
    assert not is_allowed(vault, vault.vault_path / "cuisine" / ".." / ".." / "prive.md")


def test_chemin_absolu_hors_coffre_refuse(vault: Config) -> None:
    assert not is_allowed(vault, vault.vault_path.parent / "prive.md")


@pytest.mark.parametrize("folder", [".obsidian", ".git", ".trash"])
def test_dossiers_exclus_refuses(vault: Config, folder: str) -> None:
    candidates = list((vault.vault_path / folder).glob("*.md"))
    assert candidates and not any(is_allowed(vault, p) for p in candidates)


def test_propositions_en_attente_refusees(vault: Config) -> None:
    proposal = vault.vault_path / vault.inbox_folder / "Proposition.md"
    proposal.parent.mkdir()
    proposal.write_text("# pas encore validé\n", encoding="utf-8")
    assert not is_allowed(vault, proposal)


@pytest.mark.parametrize("path", ["_A_VALIDER/Note.md", ".OBSIDIAN/Note.md", "Archives/Note.md"])
def test_dossiers_exclus_refuses_quelle_que_soit_la_casse(vault: Config, path: str) -> None:
    # Dossiers absents du disque : resolve() garde l'écriture demandée, comme sur macOS.
    config = Config(vault_path=vault.vault_path, excluded=vault.excluded | {"archives"})
    assert not is_allowed(config, vault.vault_path.joinpath(*path.split("/")))


def test_lien_symbolique_vers_l_exterieur_refuse(vault: Config) -> None:
    link = vault.vault_path / "cuisine" / "Raccourci.md"
    try:
        link.symlink_to(vault.vault_path.parent / "prive.md")
    except OSError:
        pytest.skip("création de liens symboliques non autorisée sur ce système")
    assert not is_allowed(vault, link)


def test_iter_notes_ne_liste_que_les_notes_autorisees(vault: Config) -> None:
    names = [p.relative_to(vault.vault_path).as_posix() for p in iter_notes(vault)]
    assert names == ["_systeme/reveil.md", "cuisine/Recette.md"]


# --- Sommaire, lecture et recherche -------------------------------------------

from radastra.vault import NoteNotFound, list_notes, matches, read_note, search_notes


def _write(config: Config, relative: str, text: str, newline: str = "\n") -> None:
    file = config.vault_path / relative
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8", newline=newline)


def test_sommaire_lit_les_proprietes(vault: Config) -> None:
    _write(vault, "cuisine/Pain.md", "---\ntitle: Pain au levain\ndomain: cuisine\nsummary: Recette du pain.\n---\n# Pain\n")
    pain = next(n for n in list_notes(vault) if n.path == "cuisine/Pain.md")
    assert (pain.title, pain.domain, pain.summary) == ("Pain au levain", "cuisine", "Recette du pain.")


def test_sommaire_survit_a_un_entete_casse(vault: Config) -> None:
    _write(vault, "cuisine/Cassee.md", "---\ntitle: [pas fermé\n---\n# x\n")
    cassee = next(n for n in list_notes(vault) if n.path == "cuisine/Cassee.md")
    assert cassee.title == "Cassee"


def test_lecture_par_chemin_relatif(vault: Config) -> None:
    assert read_note(vault, "cuisine/Recette.md") == "# test\n"


@pytest.mark.parametrize(
    "path", ["../prive.md", ".obsidian/workspace.md", ".trash/Vieille note.md", "absente.md", "cuisine"]
)
def test_lecture_refusee(vault: Config, path: str) -> None:
    with pytest.raises(NoteNotFound):
        read_note(vault, path)


def test_f2_bom_et_crlf(vault: Config) -> None:
    """Cas F2 : une note en \r\n avec BOM se lit comme sa version \n sans BOM."""
    _write(vault, "cuisine/Windows.md", "﻿# Titre\nligne\n", newline="\r\n")
    assert read_note(vault, "cuisine/Windows.md") == "# Titre\nligne\n"


@pytest.mark.parametrize(
    ("query", "line", "expected"),
    [
        ("carnet", "Le Carnet Doré", True),
        ("dore", "Le Carnet Doré", True),
        ("DORÉ carnet", "Le Carnet Doré", True),
        ("carnet tournage", "Le Carnet Doré", False),
        ("", "n'importe quoi", False),
    ],
)
def test_correspondance(query: str, line: str, expected: bool) -> None:
    assert matches(query, line) is expected


def test_recherche_ignore_les_dossiers_interdits(vault: Config) -> None:
    _write(vault, "cuisine/Pain.md", "# Pain\nfarine et levain\n")
    _write(vault, ".trash/Ancien.md", "levain oublié\n")
    hits = search_notes(vault, "levain")
    assert [(h.path, h.line) for h in hits] == [("cuisine/Pain.md", "farine et levain")]
