"""Choisir son coffre depuis la fenêtre (section 24, J1 à J9)."""

import tomllib
from pathlib import Path

import pytest

from radastra import choose_vault as cv
from radastra.config import Config, load_config
from radastra.ui import app

WEB = Path(app.__file__).resolve().parent / "web"
SESSION = (WEB / "session.js").read_text(encoding="utf-8")
BRIDGE = (WEB / "bridge.js").read_text(encoding="utf-8")

CONFIG = """# Ma configuration : ce commentaire doit rester.
language = "auto"

[vault]
# Chemin du coffre.
path = "{old}"
excluded = [".obsidian", ".git"]

[remote]
domains = ["explorations"]
"""


def note(folder: Path, name: str = "Note.md") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text("---\nformat: 1\ntitle: Note\ntype: idea\nsummary: x\n---\nTexte\n", encoding="utf-8")
    return path


@pytest.fixture
def setup(tmp_path, monkeypatch):
    """Dossier de Radastra, configuration réelle sur un ancien coffre, fenêtre au sélecteur simulé."""
    home = tmp_path / "radastra"
    home.mkdir()
    old = tmp_path / "ancien"
    note(old)
    config_path = home / "config.toml"
    config_path.write_text(CONFIG.format(old=old.as_posix()), encoding="utf-8")
    monkeypatch.setenv("RADASTRA_CONFIG", str(config_path))
    bridge = app.Bridge(load_config(config_path))
    chosen: list[Path | None] = [None]
    monkeypatch.setattr(bridge, "_ask_folder", lambda: chosen[0])
    return bridge, config_path, chosen, tmp_path


# --- J1 : le bouton et le sélecteur ----------------------------------------------------------------


def test_annuler_ne_change_rien(setup) -> None:
    """J1 : sélecteur fermé sans choix, configuration intacte."""
    bridge, config_path, _chosen, _tmp = setup
    before = config_path.read_bytes()
    assert bridge.choose_vault() == {"status": "cancelled"}
    assert config_path.read_bytes() == before


def test_dossier_venu_du_selecteur_seulement() -> None:
    """J1 : la page n'envoie jamais de chemin ; choose_vault n'a aucun argument."""
    assert 'chooseVault: function () { return window.RadastraBridge._call("choose_vault"); }' in BRIDGE
    assert "confirm_vault(starter === true)" in BRIDGE
    assert "window.create_file_dialog(webview.FileDialog.FOLDER" in Path(app.__file__).read_text(encoding="utf-8")


def test_boutons_de_la_page() -> None:
    """J1 : « Choisir mon coffre » dans le bandeau de l'exemple, « Changer de coffre » dans les Réglages."""
    assert "var pick = button(texts.vault_choose" in SESSION
    assert 'document.getElementById("vault-choose")' in SESSION
    for page in ("index.html", "demo.html"):
        html = (WEB / page).read_text(encoding="utf-8")
        # Rubrique à part, « Changer de coffre » en premier : plus de confusion avec « Revoir la visite ».
        section = html[html.index('<div id="vault-section"'):]
        assert section.index('id="vault-choose"') < section.index('id="example-open"') < section.index("</div>")
        assert html.index('id="tour-again"') < html.index('id="vault-section"')
        assert '<div id="choose" class="choose" role="alertdialog"' in html
    # Page de démonstration : sans session, init s'arrête avant d'afficher le bouton.
    assert SESSION.index("if (!session) return;") < SESSION.index('getElementById("vault-choose")')


def test_dossier_avec_notes_utilise_tout_de_suite(setup) -> None:
    """J1, J6, J8 : un coffre avec des notes devient le coffre, la fenêtre l'affiche."""
    bridge, config_path, chosen, tmp = setup
    new = tmp / "nouveau"
    note(new / "cuisine")
    chosen[0] = new
    assert bridge.choose_vault() == {"status": "done"}
    assert load_config(config_path).vault_path == new.resolve()
    session = bridge.get_graph()["session"]
    assert session["vault_changed"] is True and session["example"] is False


# --- J2, J3 : dossier sans note, dossier vide -------------------------------------------------------


def test_dossier_sans_note_demande_confirmation(setup) -> None:
    """J2 : question d'abord, rien d'écrit ; oui : le dossier devient le coffre."""
    bridge, config_path, chosen, tmp = setup
    folder = tmp / "Documents"
    folder.mkdir()
    (folder / "facture.pdf").write_bytes(b"%PDF")
    note(folder / ".cache")  # une note cachée ne compte pas
    chosen[0] = folder
    before = config_path.read_bytes()
    assert bridge.choose_vault() == {"status": "no_notes", "name": "Documents"}
    assert config_path.read_bytes() == before
    assert bridge.confirm_vault(True) == {"status": "failed"}  # pas de coffre de départ par-dessus des fichiers
    assert bridge.choose_vault()["status"] == "no_notes"
    assert bridge.confirm_vault(False) == {"status": "done"}
    assert load_config(config_path).vault_path == folder.resolve()


def test_dossier_vide_coffre_de_depart(setup, monkeypatch) -> None:
    """J3, J4 : coffre de départ copié dans la langue de l'interface, réglages de cette langue."""
    bridge, config_path, chosen, tmp = setup
    monkeypatch.setattr("radastra.i18n.current_language", lambda: "fr")
    folder = tmp / "MonCoffre"
    folder.mkdir()
    chosen[0] = folder
    assert bridge.choose_vault() == {"status": "empty", "name": "MonCoffre"}
    assert bridge.confirm_vault(True) == {"status": "done"}
    assert (folder / "_systeme" / "reveil.md").is_file()
    assert (folder / "explorations" / "Premiers pas.md").is_file()
    config = load_config(config_path)
    assert (config.vault_path, config.system_folder, config.inbox_folder) == (folder.resolve(), "_systeme", "_a_valider")


def test_confirmation_sans_question(setup) -> None:
    """J2, J3 : confirm_vault sans dossier en attente ne fait rien."""
    bridge, _config_path, _chosen, _tmp = setup
    assert bridge.confirm_vault(True) == {"status": "failed"}


def test_copie_jamais_par_dessus(tmp_path) -> None:
    """J3 : le coffre de départ ne s'écrit que dans un dossier vide."""
    folder = tmp_path / "plein"
    folder.mkdir()
    (folder / "garder.txt").write_text("à moi", encoding="utf-8")
    with pytest.raises(FileExistsError):
        cv.copy_starter(folder, "fr")
    assert [p.name for p in folder.iterdir()] == ["garder.txt"]


# --- J4 : langue du coffre ---------------------------------------------------------------------------


def test_coffre_anglais_reconnu(setup) -> None:
    """J4 : un coffre avec _system prend les réglages anglais."""
    bridge, config_path, chosen, tmp = setup
    new = tmp / "english"
    (new / "_system").mkdir(parents=True)
    note(new / "ideas")
    chosen[0] = new
    assert bridge.choose_vault() == {"status": "done"}
    vault = tomllib.loads(config_path.read_text(encoding="utf-8"))["vault"]
    assert (vault["system_folder"], vault["inbox_folder"], vault["templates_folder"]) == ("_system", "_inbox", "_system/templates")


def test_langue_inconnue_reglages_gardes(tmp_path) -> None:
    """J4 : sans dossier système reconnu, seul le chemin change."""
    assert cv.vault_language(tmp_path) is None
    assert cv.vault_settings(tmp_path, None) == {"path": tmp_path.resolve().as_posix()}


# --- J5 : dossiers refusés ---------------------------------------------------------------------------


def test_refus(setup) -> None:
    """J5 : racine du disque, dossier de Radastra, son contenu, ce qui le contient, copie de l'exemple."""
    bridge, config_path, chosen, tmp = setup
    home = config_path.parent
    (home / "exemple" / "fr").mkdir(parents=True)
    anchor = Path(tmp.anchor)
    assert cv.refusal(anchor, home) == "root"
    assert cv.refusal(home, home) == "radastra"
    assert cv.refusal(home / "exemple" / "fr", home) == "radastra"
    assert cv.refusal(tmp, home) == "radastra"
    assert cv.refusal(tmp / "absent", home) == "missing"
    elsewhere = tmp / "copie"
    elsewhere.mkdir()
    (elsewhere / ".radastra-exemple").write_text("fr", encoding="utf-8")
    assert cv.refusal(elsewhere, home) == "radastra"
    before = config_path.read_bytes()
    chosen[0] = home / "exemple" / "fr"
    assert bridge.choose_vault() == {"status": "refused", "reason": "radastra"}
    assert config_path.read_bytes() == before


# --- J6, J7 : écriture de la configuration ---------------------------------------------------------


def test_seul_le_chemin_change(setup) -> None:
    """J6 : commentaires, ordre et autres réglages identiques ; une seule ligne change."""
    bridge, config_path, chosen, tmp = setup
    before = config_path.read_text(encoding="utf-8").splitlines()
    new = tmp / "nouveau"
    note(new)
    chosen[0] = new
    assert bridge.choose_vault() == {"status": "done"}
    after = config_path.read_text(encoding="utf-8").splitlines()
    changed = [(a, b) for a, b in zip(before, after) if a != b]
    assert len(before) == len(after) and len(changed) == 1
    assert changed[0][1] == f'path = "{new.resolve().as_posix()}"'
    assert tomllib.loads("\n".join(after))["remote"]["domains"] == ["explorations"]


def test_cles_et_section_absentes(tmp_path) -> None:
    """J6 : clé absente ajoutée en tête de la section ; section absente ajoutée à la fin ; table en ligne refusée."""
    text = cv._set_keys('[vault]\nexcluded = []\n', "vault", {"path": "C:/x"})
    assert text == '[vault]\npath = "C:/x"\nexcluded = []\n'
    text = cv._set_keys('language = "fr"\n', "vault", {"path": "C:/x"})
    assert tomllib.loads(text) == {"language": "fr", "vault": {"path": "C:/x"}}
    with pytest.raises(ValueError):
        cv._set_keys('vault = { path = "C:/y" }\n', "vault", {"path": "C:/x"})
    quoted = cv._set_keys("[vault]\n", "vault", {"path": 'C:/a "b"\\c'})
    assert tomllib.loads(quoted)["vault"]["path"] == 'C:/a "b"\\c'


def test_sans_configuration_fichier_minimal(tmp_path, monkeypatch) -> None:
    """J6 : premier lancement, aucune configuration : un fichier minimal est créé où il est attendu."""
    home = tmp_path / "radastra"
    config_path = home / "config.toml"
    monkeypatch.setenv("RADASTRA_CONFIG", str(config_path))
    bridge = app.Bridge(None, home)
    assert bridge.get_graph()["session"]["example"] is True
    new = tmp_path / "coffre"
    note(new)
    monkeypatch.setattr(bridge, "_ask_folder", lambda: new)
    assert bridge.choose_vault() == {"status": "done"}
    assert tomllib.loads(config_path.read_text(encoding="utf-8")) == {"language": "auto", "vault": {"path": new.resolve().as_posix()}}
    assert not config_path.with_name("config.toml.bak").exists()
    session = bridge.get_graph()["session"]
    assert session["example"] is False and session["has_real"] is True and session["vault_changed"] is True


def test_copie_de_securite_et_retour_arriere(setup, monkeypatch) -> None:
    """J7 : .bak avant écriture ; configuration illisible après écriture : l'ancienne est remise."""
    bridge, config_path, chosen, tmp = setup
    before = config_path.read_bytes()
    new = tmp / "nouveau"
    note(new)
    chosen[0] = new

    from radastra.config import ConfigError

    def broken(path):
        raise ConfigError("cassée")

    monkeypatch.setattr("radastra.config.load_config", broken)
    assert bridge.choose_vault() == {"status": "failed"}
    assert config_path.read_bytes() == before
    assert config_path.with_name("config.toml.bak").read_bytes() == before
    assert not config_path.with_name("config.toml.tmp").exists()


# --- J8, J9 ------------------------------------------------------------------------------------------


def test_apres_changement_message_claude() -> None:
    """J8 : la page se recharge, puis dit de redémarrer l'application Claude."""
    assert 'if (status === "done") {\n      window.location.reload();' in SESSION
    assert "if (session.vault_changed) showChanged();" in SESSION
    assert "texts.vault_changed" in SESSION


def test_coffre_de_depart_dans_le_paquet() -> None:
    """J9 : le coffre de départ est dans le paquet, à côté du code."""
    assert cv.STARTER_ROOT == Path(cv.__file__).resolve().parent / "starter_vault"
    for language, system in (("fr", "_systeme"), ("en", "_system")):
        assert (cv.STARTER_ROOT / language / system).is_dir()


def test_bridge_sans_fenetre(tmp_path) -> None:
    """J1 : hors fenêtre (tests, pas de pywebview lancé), le sélecteur ne s'ouvre pas."""
    bridge = app.Bridge(Config(vault_path=tmp_path.resolve()))
    assert bridge._window is None
