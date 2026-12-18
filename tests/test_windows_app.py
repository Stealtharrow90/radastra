"""Application Windows : lanceur de la fenêtre et recette de construction (section 28)."""

import importlib.util
import sys
from pathlib import Path

import pytest

PACKAGING = Path(__file__).resolve().parent.parent / "packaging" / "windows"


def load_window_launcher(monkeypatch):
    """Charge `radastra_window.py` avec une boîte de dialogue factice."""
    spec = importlib.util.spec_from_file_location("radastra_window", PACKAGING / "radastra_window.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    shown = []
    monkeypatch.setattr(module, "show", shown.append)
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    monkeypatch.setattr(sys, "argv", ["radastra-ui.exe"])
    return module, shown


def test_y1_window_launcher_opens_ui(monkeypatch):
    """Y1 : radastra-ui.exe lance Radastra avec --ui."""
    module, shown = load_window_launcher(monkeypatch)
    seen = []
    monkeypatch.setattr(module, "main", lambda: seen.append(list(sys.argv[1:])))
    module.run()
    assert seen == [["--ui"]]
    assert shown == []


def test_y2_message_goes_to_dialog(monkeypatch):
    """Y2 : un message écrit sur stderr s'affiche dans une boîte de dialogue."""
    module, shown = load_window_launcher(monkeypatch)

    def failing_main():
        print("WebView2 introuvable", file=sys.stderr)
        sys.exit(1)

    monkeypatch.setattr(module, "main", failing_main)
    module.run()
    assert shown == ["WebView2 introuvable"]


def test_y2_unexpected_error_without_trace(monkeypatch):
    """Y2 : une erreur imprévue donne un message court, sans trace Python."""
    module, shown = load_window_launcher(monkeypatch)

    def broken_main():
        raise RuntimeError("détail interne")

    monkeypatch.setattr(module, "main", broken_main)
    module.run()
    assert shown == ["RuntimeError"]


@pytest.mark.parametrize("folder", ["ui/web", "locales", "example_vault", "starter_vault", "wordlists"])
def test_y3_shipped_files_are_package_data(folder):
    """Y3 : les fichiers livrés sont dans le paquet, que la recette recopie en entier."""
    import radastra

    assert (Path(radastra.__file__).parent / folder).is_dir()
    assert 'collect_data_files("radastra")' in (PACKAGING / "radastra.spec").read_text(encoding="utf-8")


def test_y4_y5_installer_settings():
    """Y4, Y5 : installation sans administrateur, PATH ajouté puis retiré, config jamais touchée."""
    script = (PACKAGING / "radastra.iss").read_text(encoding="utf-8")
    assert "PrivilegesRequired=lowest" in script
    assert "AddToPath(" in script and "RemoveFromPath(" in script
    # Rien n'est installé ni effacé dans les dossiers de configuration.
    assert "{userappdata}" not in script and "{localappdata}" not in script


def test_y6_update_replaces_program():
    """Y6 : une mise à jour efface l'ancien dossier interne avant de recopier."""
    script = (PACKAGING / "radastra.iss").read_text(encoding="utf-8")
    assert 'Name: "{app}\\_internal"' in script
