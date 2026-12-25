"""Brancher Radastra à Claude depuis la fenêtre (section 30, B1 à B8)."""

import json
from pathlib import Path

import pytest

from radastra import connect
from radastra.config import Config
from radastra.i18n import set_language
from radastra.ui import app


@pytest.fixture
def place(tmp_path, monkeypatch):
    """Un ordinateur Windows inventé : dossiers de Claude, programme installé."""
    monkeypatch.setattr(connect.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    program = tmp_path / "Programmes" / "Radastra"
    program.mkdir(parents=True)
    (program / "radastra.exe").write_bytes(b"")
    monkeypatch.setattr(connect.sys, "executable", str(program / "radastra-ui.exe"))
    return tmp_path


def make(folder: Path, content: str | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / connect.FILE_NAME
    if content is not None:
        path.write_text(content, encoding="utf-8")
    return path


def backups(path: Path) -> list[Path]:
    return list(path.parent.glob("*" + connect.BACKUP_SUFFIX + "*"))


def test_place_du_fichier(place):
    """B2 : la place la plus récente gagne, même sans fichier ; aucun dossier, rien n'est créé."""
    assert connect.desktop_config_path() is None
    assert connect.status(None)["desktop"] == "missing"
    assert connect.connect_desktop(None)["ok"] is False and not (place / "Roaming").exists()
    roaming = make(place / "Roaming" / "Claude", "{}")
    assert connect.desktop_config_path() == roaming
    package = make(place / "Local" / "Packages" / "Claude_abc" / "LocalCache" / "Roaming" / "Claude")
    assert connect.desktop_config_path() == roaming  # dossier du paquet sans fichier
    package.write_text("{}", encoding="utf-8")
    assert connect.desktop_config_path() == package
    recent = make(place / "Local" / "Claude-Data" / "claude_abc")
    assert connect.desktop_config_path() == recent


def test_brancher_garde_le_reste(place):
    """B4 : une entrée de plus, le reste intact, une copie de sécurité à l'identique."""
    original = '{"mcpServers": {"autre": {"command": "x", "env": {"CLE": "é"}}}, "preferences": {"a": [1, null]}}'
    path = make(place / "Roaming" / "Claude", original)
    assert connect.status(None)["desktop"] == "off"
    result = connect.connect_desktop(None)
    assert result["ok"] is True and result["desktop"] == "on"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["mcpServers"].pop("radastra") == {"command": result["command"]}
    assert data == json.loads(original)
    assert [b.read_text(encoding="utf-8") for b in backups(path)] == [original]
    assert not list(path.parent.glob("*tmp"))


@pytest.mark.parametrize("content", [None, "", "  \n", "{}", "\ufeff{}"])
def test_fichier_absent_ou_vide(place, content):
    """B4 : dossier de Claude présent, fichier absent, vide ou avec BOM."""
    path = make(place / "Roaming" / "Claude", content)
    assert connect.connect_desktop(None)["ok"] is True
    assert "radastra" in json.loads(path.read_text(encoding="utf-8"))["mcpServers"]


@pytest.mark.parametrize("content", ["{oups", "[]", '{"mcpServers": []}', '"texte"'])
def test_fichier_illisible_jamais_touche(place, content):
    """B6 : rien n'est modifié, aucune copie."""
    path = make(place / "Roaming" / "Claude", content)
    assert connect.status(None)["desktop"] == "unreadable"
    assert connect.connect_desktop(None)["ok"] is False
    assert path.read_text(encoding="utf-8") == content and not backups(path)


def test_ecriture_impossible(place, monkeypatch):
    """B6 : une erreur du disque est dite, le fichier garde son contenu."""
    path = make(place / "Roaming" / "Claude", "{}")

    def refuse(self, target):
        raise PermissionError(target)

    monkeypatch.setattr(Path, "replace", refuse)
    result = connect.connect_desktop(None)
    assert result["ok"] is False and result["failed"] is True and result["desktop"] == "off"
    assert path.read_text(encoding="utf-8") == "{}"


def test_deja_branche_ou_a_reparer(place):
    """B5 : une entrée qui marche n'est jamais modifiée ; un programme disparu est remplacé."""
    works = json.dumps({"mcpServers": {"radastra": {"command": "uv", "args": ["run", "radastra"]}}})
    path = make(place / "Roaming" / "Claude", works)
    assert connect.connect_desktop(None)["ok"] is True
    assert path.read_text(encoding="utf-8") == works and not backups(path)
    gone = str(place / "parti" / "radastra.exe")
    path.write_text(json.dumps({"mcpServers": {"radastra": {"command": gone, "args": ["x"], "env": {"A": "b"}}}}),
                    encoding="utf-8")
    assert connect.status(None)["desktop"] == "broken"
    result = connect.connect_desktop(None)
    entry = json.loads(path.read_text(encoding="utf-8"))["mcpServers"]["radastra"]
    assert result["ok"] is True and entry == {"env": {"A": "b"}, "command": result["command"]}


def test_configuration_inhabituelle(place):
    """B4 : Claude reçoit l'emplacement de la configuration quand il n'est pas standard."""
    path = make(place / "Roaming" / "Claude", "{}")
    other = place / "ailleurs" / "config.toml"
    connect.connect_desktop(other)
    entry = json.loads(path.read_text(encoding="utf-8"))["mcpServers"]["radastra"]
    assert entry["env"] == {"RADASTRA_CONFIG": str(other)}


def test_programme_provisoire(place, monkeypatch):
    """B3 : le cache de uvx n'est jamais branché."""
    make(place / "Roaming" / "Claude", "{}")
    cache = place / "uv" / "archive-v0" / "abc" / "Scripts"
    cache.mkdir(parents=True)
    (cache / "radastra.exe").write_bytes(b"")
    monkeypatch.setattr(connect.sys, "executable", str(cache / "python.exe"))
    assert connect.status(None)["desktop"] == "temporary"
    assert connect.connect_desktop(None)["ok"] is False


def test_commande_claude_code(monkeypatch):
    """B7 : commande prête à coller, guillemets compris."""
    monkeypatch.setattr(connect.sys, "platform", "win32")
    entry = {"command": r"C:\Users\L'ami Jo\radastra.exe", "env": {"RADASTRA_CONFIG": r"D:\r\config.toml"}}
    assert connect.code_command(entry) == (
        r"claude mcp add --scope user --env RADASTRA_CONFIG=D:\r\config.toml --transport stdio radastra -- "
        r"'C:\Users\L''ami Jo\radastra.exe'")
    monkeypatch.setattr(connect.sys, "platform", "linux")
    assert connect.code_command({"command": "/home/a b/radastra"}).endswith("radastra -- '/home/a b/radastra'")


def test_pont_sans_vrai_coffre(place, tmp_path):
    """B1 : sur l'exemple seul, rien à brancher et rien d'écrit."""
    path = make(place / "Roaming" / "Claude", "{}")
    set_language("fr")  # la langue du système se lit autrement selon la plateforme
    bridge = app.Bridge(None, tmp_path / "radastra")
    assert bridge.get_connection()["desktop"] == "no_vault"
    assert bridge.connect_claude()["ok"] is False
    assert path.read_text(encoding="utf-8") == "{}"


def test_recherche_du_pont(tmp_path):
    """E62 : même recherche que Claude, sans les notes cachées ; requêtes étranges sans plantage."""
    (tmp_path / "cuisine").mkdir()
    (tmp_path / "prive").mkdir()
    (tmp_path / "cuisine" / "Pain.md").write_text("---\ntitle: Pain\n---\nLe levain est prêt.\n", encoding="utf-8")
    (tmp_path / "prive" / "Secret.md").write_text("levain caché\n", encoding="utf-8")
    bridge = app.Bridge(Config(vault_path=tmp_path.resolve()))
    assert bridge.search_notes("LEVAIN pret") == {
        "items": [{"path": "cuisine/Pain.md", "title": "Pain", "line": "Le levain est prêt."}]}
    for query in ("", "   ", '"', "AND", "x" * 201, None, 3):
        assert bridge.search_notes(query) == {"items": []}


def test_plusieurs_dossiers_recents(place):
    """B2 : un vrai fichier passe avant un dossier vide ; entre deux fichiers, le dernier utilisé."""
    import os

    data = place / "Local" / "Claude-Data"
    make(data / "claude_aaa")
    real = make(data / "claude_mmm", "{}")
    assert connect.desktop_config_path() == real
    newer = make(data / "claude_bbb", "{}")
    os.utime(real, (1_000, 1_000))
    assert connect.desktop_config_path() == newer
    os.utime(newer, (500, 500))
    assert connect.desktop_config_path() == real


def test_reparer_garde_les_variables(place, tmp_path):
    """B5 : seule RADASTRA_CONFIG est corrigée ; une configuration disparue est à réparer."""
    command = str(place / "Programmes" / "Radastra" / "radastra.exe")
    env = {"FOO": "1", "RADASTRA_CONFIG": str(tmp_path / "disparu.toml")}
    path = make(place / "Roaming" / "Claude",
                json.dumps({"mcpServers": {"radastra": {"command": command, "env": env}}}))
    assert connect.status(None)["desktop"] == "broken"
    assert connect.connect_desktop(None)["ok"] is True
    entry = json.loads(path.read_text(encoding="utf-8"))["mcpServers"]["radastra"]
    assert entry == {"command": command, "env": {"FOO": "1"}}


def test_echec_sans_reste(place, monkeypatch):
    """B6 : si le remplacement échoue, le fichier temporaire (avec les clés des autres) est effacé."""
    path = make(place / "Roaming" / "Claude", '{"mcpServers": {"x": {"env": {"CLE": "s"}}}}')

    def refuse(self, target):
        raise PermissionError(target)

    monkeypatch.setattr(Path, "replace", refuse)
    assert connect.connect_desktop(None)["failed"] is True
    assert not list(path.parent.glob("*.radastra-tmp"))
    assert path.read_text(encoding="utf-8") == '{"mcpServers": {"x": {"env": {"CLE": "s"}}}}'


@pytest.mark.skipif(connect.os.name == "nt", reason="droits et liens POSIX")
def test_droits_et_lien_gardes(place, tmp_path):
    """B4 : mêmes droits pour le fichier et sa copie ; un lien reste un lien."""
    real = tmp_path / "dotfiles.json"
    real.write_text("{}", encoding="utf-8")
    real.chmod(0o600)
    link = make(place / "Roaming" / "Claude")
    link.symlink_to(real)
    assert connect.connect_desktop(None)["ok"] is True
    assert link.is_symlink() and "radastra" in real.read_text(encoding="utf-8")
    assert all(p.stat().st_mode & 0o777 == 0o600 for p in [real, *backups(real)])
