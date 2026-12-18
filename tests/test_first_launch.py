"""Premier lancement sur le coffre d'exemple (section 23, K9 à K12)."""

import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

import radastra
from radastra.config import Config
from radastra.example import (
    MARKER, copy_config, copy_path, example_language, make_copy, reads_now, reference_date, reset_copy,
)
from radastra.i18n import set_language
from radastra.ui import app

LATER = date(2027, 3, 13)  # 90 jours après la date de référence (2026-12-13)


@pytest.fixture(autouse=True)
def french():
    set_language("fr")
    yield
    set_language("auto")


# --- K9 : la copie --------------------------------------------------------------------------------


def test_langue_de_l_exemple() -> None:
    """K9 : Camille pour le français, Alex pour toute autre langue."""
    assert example_language("fr") == "fr" and example_language("fr_CH") == "fr"
    assert example_language("en") == "en" and example_language("de") == "en" and example_language("it") == "en"


def test_copie_dates_decalees(tmp_path: Path) -> None:
    """K9, K4 : copie complète, marquée, dates avancées jusqu'au jour de la copie."""
    folder = make_copy(tmp_path, "fr", LATER)
    assert folder == copy_path(tmp_path, "fr") == tmp_path / "exemple" / "fr"
    assert (folder / MARKER).is_file()
    assert len([p for p in folder.rglob("*.md") if "_a_valider" not in p.parts and "modeles" not in p.parts]) == 37
    levain = (folder / "cuisine" / "Levain.md").read_text(encoding="utf-8")
    assert "updated: 2026-12-04" in (Path(radastra.example.EXAMPLE_ROOT) / "fr" / "cuisine" / "Levain.md").read_text(
        encoding="utf-8")
    assert "updated: 2027-03-04" in levain  # même âge (9 jours) le jour de la copie
    # Les noms des propositions portent aussi une date : décalés de même.
    assert sorted(p.name[:10] for p in (folder / "_a_valider").glob("*.md")) == ["2027-03-10", "2027-03-11"]
    assert not list(tmp_path.glob("exemple/*.tmp"))
    data = (folder / "cuisine" / "Levain.md").read_bytes()
    assert b"\r" not in data


def test_copie_existante_reprise(tmp_path: Path) -> None:
    """K9 : une copie déjà faite garde les changements de la personne."""
    folder = make_copy(tmp_path, "en", LATER)
    note = folder / "cooking" / "Starter.md"
    note.write_text("changed by the person\n", encoding="utf-8")
    assert make_copy(tmp_path, "en") == folder
    assert note.read_text(encoding="utf-8") == "changed by the person\n"


# --- K10 : remise à neuf ----------------------------------------------------------------------------


def test_remise_a_neuf(tmp_path: Path) -> None:
    """K10 : changements effacés, note ajoutée effacée, coffre livré recopié."""
    folder = make_copy(tmp_path, "fr", LATER)
    (folder / "cuisine" / "Levain.md").write_text("abîmé\n", encoding="utf-8")
    (folder / "cuisine" / "Nouvelle.md").write_text("en plus\n", encoding="utf-8")
    reset_copy(tmp_path, "fr", LATER)
    assert "abîmé" not in (folder / "cuisine" / "Levain.md").read_text(encoding="utf-8")
    assert not (folder / "cuisine" / "Nouvelle.md").exists()
    assert (folder / MARKER).is_file()


# --- K11 : jamais un dossier étranger -------------------------------------------------------------------


def test_dossier_etranger_jamais_touche(tmp_path: Path) -> None:
    """K11 : un dossier exemple/<langue> sans marqueur n'est ni écrasé ni effacé."""
    foreign = copy_path(tmp_path, "fr")
    foreign.mkdir(parents=True)
    (foreign / "mien.md").write_text("à moi\n", encoding="utf-8")
    with pytest.raises(FileExistsError):
        make_copy(tmp_path, "fr", LATER)
    with pytest.raises(FileExistsError):
        reset_copy(tmp_path, "fr", LATER)
    assert [p.name for p in foreign.iterdir()] == ["mien.md"]


# --- K12 : la fenêtre et le pont --------------------------------------------------------------------


def test_pont_sans_configuration(tmp_path: Path) -> None:
    """K9, K12 : sans configuration, le pont montre la copie, avec le bandeau et les lectures inventées."""
    bridge = app.Bridge(None, tmp_path)
    data = bridge.get_graph()
    assert data["session"] == {"example": True, "person": "Camille", "has_real": False, "can_open_example": True,
                               "vault_changed": False}
    assert len(data["nodes"]) == 37
    reads = bridge.get_reads()
    assert reads["enabled"] and len(reads["items"]) == 6
    assert bridge.open_real() == {"ok": False}  # aucun vrai coffre où revenir
    assert bridge.get_note("cuisine/Levain.md")["path"] == "cuisine/Levain.md"


def test_pont_remise_a_neuf(tmp_path: Path) -> None:
    """K10 : la remise à neuf par le pont recopie l'exemple affiché."""
    bridge = app.Bridge(None, tmp_path)
    note = copy_path(tmp_path, "fr") / "cuisine" / "Levain.md"
    note.write_text("abîmé\n", encoding="utf-8")
    assert bridge.reset_example() == {"ok": True}
    assert "abîmé" not in note.read_text(encoding="utf-8")


def test_pont_entre_vrai_coffre_et_exemple(tmp_path: Path) -> None:
    """K12 : aller-retour ; jamais de remise à neuf ni de lectures inventées sur le vrai coffre."""
    vault = tmp_path / "coffre"
    (vault / "travail").mkdir(parents=True)
    (vault / "travail" / "Projet.md").write_text("---\ntitle: Projet\ntype: project\n---\n# Projet\n", encoding="utf-8")
    real = Config(vault_path=vault.resolve(), ui_storage=tmp_path / "fenetre")
    bridge = app.Bridge(real)
    assert bridge.get_graph()["session"] == {"example": False, "person": "", "has_real": True, "can_open_example": True,
                                                  "vault_changed": False}
    assert bridge.reset_example() == {"ok": False}
    assert bridge.get_reads()["enabled"] is False  # aucune lecture vraie configurée, et rien d'inventé
    assert not copy_path(tmp_path, "fr").exists()  # rien copié avant qu'on le demande

    assert bridge.open_example() == {"ok": True}
    shown = bridge.get_graph()
    assert shown["session"]["example"] and shown["session"]["has_real"] and len(shown["nodes"]) == 37
    assert bridge.get_reads()["items"]

    assert bridge.open_real() == {"ok": True}
    back = bridge.get_graph()
    assert [n["id"] for n in back["nodes"]] == ["travail/Projet.md"]


def test_pont_dossier_etranger(tmp_path: Path) -> None:
    """K11 : un dossier étranger à la place de la copie : refus poli, rien d'écrit."""
    real = Config(vault_path=tmp_path.resolve(), ui_storage=tmp_path / "fenetre")
    foreign = copy_path(tmp_path, "fr")
    foreign.mkdir(parents=True)
    bridge = app.Bridge(real)
    assert bridge.open_example() == {"ok": False}
    assert list(foreign.iterdir()) == []


def test_copie_sans_vraies_lectures(tmp_path: Path) -> None:
    """K12 : la configuration de la copie n'a ni lectures vraies ni mesure des tokens."""
    make_copy(tmp_path, "en", LATER)
    config = copy_config(tmp_path, "en")
    assert config.reads_path is None and config.usage_path is None
    assert config.system_folder == "_system" and config.inbox_folder == "_inbox"
    assert config.known_domains == {"cooking", "travel", "music", "reading", "explorations"}


def test_lectures_inventees_datees() -> None:
    """K5, K12 : lectures du manifeste, les plus récentes d'abord, datées depuis maintenant."""
    now = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)
    items = reads_now("en", now)["items"]
    assert items[0]["path"] == "cooking/Sourdough bread.md" and items[0]["time"] == "2027-01-01T11:59:00+00:00"
    assert [i["time"] for i in items] == sorted((i["time"] for i in items), reverse=True)
    assert reference_date()  # le manifeste est lisible


# --- K9 : le lancement ------------------------------------------------------------------------------


def test_lancement_ui_sans_configuration(tmp_path: Path, monkeypatch) -> None:
    """K9 : `radastra --ui` sans configuration ouvre la fenêtre sur l'exemple, dans le dossier attendu."""
    called = {}
    monkeypatch.setenv("RADASTRA_CONFIG", str(tmp_path / "config.toml"))
    monkeypatch.setattr(sys, "argv", ["radastra", "--ui"])
    monkeypatch.setattr(app, "run_ui", lambda config, home=None: called.update(config=config, home=home) or 0)
    with pytest.raises(SystemExit) as stop:
        radastra.main()
    assert stop.value.code == 0
    assert called == {"config": None, "home": tmp_path}


def test_autres_commandes_sans_configuration(tmp_path: Path, monkeypatch, capsys) -> None:
    """K9 : sans --ui, une configuration absente reste une erreur."""
    monkeypatch.setenv("RADASTRA_CONFIG", str(tmp_path / "config.toml"))
    monkeypatch.setattr(sys, "argv", ["radastra", "--lint"])
    with pytest.raises(SystemExit) as stop:
        radastra.main()
    assert stop.value.code == 1
    assert "config.toml" in capsys.readouterr().err


def test_configuration_invalide_reste_une_erreur(tmp_path: Path, monkeypatch, capsys) -> None:
    """K9 : une configuration présente mais invalide n'ouvre pas l'exemple."""
    broken = tmp_path / "config.toml"
    broken.write_text("[vault]\n", encoding="utf-8")
    monkeypatch.setenv("RADASTRA_CONFIG", str(broken))
    monkeypatch.setattr(sys, "argv", ["radastra", "--ui"])
    monkeypatch.setattr(app, "run_ui", lambda *a, **k: pytest.fail("la fenêtre ne doit pas s'ouvrir"))
    with pytest.raises(SystemExit) as stop:
        radastra.main()
    assert stop.value.code == 1
    assert "vault.path" in capsys.readouterr().err
