"""Emplacement de la configuration (section 13, C1 à C7).

Les tests simulent Windows ou Linux en changeant sys.platform et les variables
d'environnement : ils tournent de la même façon sur toutes les machines.
"""

import sys
from pathlib import Path

import pytest

from radastra.config import ConfigError, find_config_path

MSIX_SUFFIX = Path("LocalCache") / "Roaming" / "Radastra" / "config.toml"


def write_config(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('language = "fr"\n', encoding="utf-8")
    return path


@pytest.fixture
def windows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Un faux profil Windows vide : %APPDATA% et %LOCALAPPDATA% dans tmp_path."""
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("RADASTRA_CONFIG", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    return tmp_path


def standard(root: Path) -> Path:
    return root / "Roaming" / "Radastra" / "config.toml"


def msix(root: Path, package: str = "Claude_abc123") -> Path:
    return root / "Local" / "Packages" / package / MSIX_SUFFIX


def test_variable_seule(windows: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """C1 : RADASTRA_CONFIG gagne, même quand l'emplacement standard existe."""
    write_config(standard(windows))
    chosen = write_config(windows / "ailleurs" / "config.toml")
    monkeypatch.setenv("RADASTRA_CONFIG", str(chosen))
    assert find_config_path() == chosen


def test_variable_absente_sans_repli(windows: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """C1 : fichier de RADASTRA_CONFIG absent → erreur, pas de recherche ailleurs."""
    write_config(standard(windows))
    missing = windows / "absent.toml"
    monkeypatch.setenv("RADASTRA_CONFIG", str(missing))
    with pytest.raises(ConfigError, match="absent.toml"):
        find_config_path()


def test_emplacement_standard(windows: Path) -> None:
    """C2."""
    path = write_config(standard(windows))
    assert find_config_path() == path


def test_copie_msix(windows: Path) -> None:
    """C3 : emplacement standard absent, une seule copie dans un paquet Claude."""
    path = write_config(msix(windows))
    assert find_config_path() == path


def test_paquet_sans_config_ignore(windows: Path) -> None:
    """C3 : un autre paquet Claude sans configuration Radastra ne compte pas."""
    (windows / "Local" / "Packages" / "Claude_vide" / "LocalCache").mkdir(parents=True)
    path = write_config(msix(windows))
    assert find_config_path() == path


def test_autre_application_ignoree(windows: Path) -> None:
    """C3 : seuls les paquets Claude_* sont fouillés."""
    write_config(msix(windows, package="AutreAppli_xyz"))
    with pytest.raises(ConfigError):
        find_config_path()


def test_standard_gagne(windows: Path) -> None:
    """C4 : les deux existent → l'emplacement standard."""
    path = write_config(standard(windows))
    write_config(msix(windows))
    assert find_config_path() == path


def test_plusieurs_paquets_refuses(windows: Path) -> None:
    """C5 : jamais de choix au hasard ; le message liste les deux fichiers."""
    first = write_config(msix(windows, "Claude_aaa"))
    second = write_config(msix(windows, "Claude_bbb"))
    with pytest.raises(ConfigError) as error:
        find_config_path()
    assert str(first) in str(error.value)
    assert str(second) in str(error.value)


def test_rien_trouve(windows: Path) -> None:
    """C6 : le message liste tous les emplacements essayés."""
    with pytest.raises(ConfigError) as error:
        find_config_path()
    message = str(error.value)
    assert str(standard(windows)) in message
    assert "Claude_*" in message


def test_pas_de_msix_hors_windows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """C7 : sous Linux, une copie MSIX n'est jamais cherchée ni utilisée."""
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("RADASTRA_CONFIG", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    write_config(msix(tmp_path))
    with pytest.raises(ConfigError) as error:
        find_config_path()
    assert "Claude_*" not in str(error.value)
    path = write_config(tmp_path / "xdg" / "Radastra" / "config.toml")
    assert find_config_path() == path
