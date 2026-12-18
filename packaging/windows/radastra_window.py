"""Lanceur de la fenêtre « galaxie » pour l'application Windows (`radastra-ui.exe`).

Ce programme n'a pas de console : le raccourci du menu Démarrer ouvre la
fenêtre sans écran noir derrière. Comme personne ne verrait un message écrit
dans la console, tout ce que Radastra écrirait (une erreur traduite, par
exemple) s'affiche à la place dans une boîte de dialogue Windows (E10 : jamais
de trace d'erreur Python).
"""

import ctypes
import io
import sys

from radastra import main


def show(text: str) -> None:
    """Boîte de dialogue Windows avec le message, icône d'avertissement."""
    ctypes.windll.user32.MessageBoxW(None, text, "Radastra", 0x30)


def run() -> None:
    captured = io.StringIO()
    sys.stdout = captured
    sys.stderr = captured
    sys.argv = [sys.argv[0], "--ui"]
    try:
        main()
    except SystemExit:
        pass
    except Exception as error:  # imprévu : un message court, jamais de trace
        captured.write(type(error).__name__)
    text = captured.getvalue().strip()
    if text:
        show(text)


if __name__ == "__main__":
    run()
