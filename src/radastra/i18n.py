"""Traductions : textes affichés lus dans locales/<langue>.json, repli sur l'anglais."""

import json
import locale
import sys
from functools import cache
from pathlib import Path

# Dossier locales/ à la racine du dépôt (src/radastra/i18n.py -> remonter de 3 niveaux).
# Dans le paquet : installé avec Radastra depuis PyPI (K13).
LOCALES_DIR = Path(__file__).resolve().parent / "locales"
FALLBACK = "en"

_language = FALLBACK


def detect_system_language() -> str:
    """Code à deux lettres de la langue du système (« fr », « en »…)."""
    if sys.platform == "win32":
        # Sous Windows, getlocale() renvoie « French_Switzerland » : on demande
        # plutôt le code de langue de l'interface, converti en « fr_CH ».
        import ctypes

        lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        name = locale.windows_locale.get(lcid, FALLBACK)
    else:
        name = locale.getlocale()[0] or FALLBACK
    return name.split("_")[0].lower()


def set_language(language: str) -> None:
    """Choisit la langue : « auto » suit le système, sinon un code comme « fr »."""
    global _language
    _language = detect_system_language() if language == "auto" else language


def current_language() -> str:
    """Code de la langue choisie (« fr », « en »…)."""
    return _language


@cache
def _load(language: str) -> dict[str, str]:
    path = LOCALES_DIR / f"{language}.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def t(key: str, **values: object) -> str:
    """Texte traduit pour `key`, avec ses {variables} remplacées.

    Clé absente dans la langue choisie -> anglais ; absente partout -> la clé elle-même.
    """
    text = _load(_language).get(key) or _load(FALLBACK).get(key) or key
    return text.format(**values)


set_language("auto")
