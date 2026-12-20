"""Données de la page de démonstration, tirées du coffre d'exemple (section 23).

Une seule source : `demo-data.js` est fabriqué par `scripts/build_demo.py` à partir
des vraies notes de `example_vault/<langue>`, avec le vrai code de Radastra
(galaxie, boîte à valider, lecture des notes). Un test vérifie que le fichier
livré correspond toujours à ce que produit cette fonction.
"""

import json
from pathlib import Path

from radastra.config import Config
from radastra.example import EXAMPLE_ROOT, FOLDERS, example_reads, reference_date
from radastra.i18n import set_language
from radastra.inbox import pending_proposals
from radastra.ui.graph import graph_data
from radastra.ui.reader import note_text


HEADER = (
    "// Coffre d'exemple de Radastra (notes de Camille, personne inventée) pour la page de démonstration.\n"
    "// Fichier fabriqué par scripts/build_demo.py à partir de example_vault/ : ne pas le modifier à la main.\n"
)


def example_config(language: str, root: Path = EXAMPLE_ROOT) -> Config:
    """Configuration qui lit le coffre d'exemple d'une langue, tel qu'il est livré."""
    system, inbox, templates = FOLDERS[language]
    return Config(vault_path=(root / language).resolve(), system_folder=system, inbox_folder=inbox,
                  templates_folder=templates, language=language)


def demo_data(language: str = "fr", root: Path = EXAMPLE_ROOT) -> dict:
    """Tout ce que la démo donne à la page : galaxie, textes, notes, propositions, lectures.

    Les âges sont calculés à la date de référence du coffre : la démo garde les
    mêmes couleurs, quel que soit le jour où elle est fabriquée.
    """
    set_language(language)
    config = example_config(language, root)
    data = graph_data(config, reference_date(root))
    data.pop("version", None)  # E57 : demo-data.js reste le même d'une version à l'autre
    data["formats"] = {"date": None, "time": None, "am": None, "pm": None}  # la démo suit la langue (E44)
    data["bodies"] = {node["id"]: note_text(config, node["id"])["body"] for node in data["nodes"]}
    data["inbox"] = pending_proposals(config)
    data["reads"] = example_reads(language, root)
    return data


def demo_script(language: str = "fr", root: Path = EXAMPLE_ROOT) -> str:
    """Texte complet de demo-data.js."""
    body = json.dumps(demo_data(language, root), ensure_ascii=False, indent=1)
    return f"{HEADER}window.RADASTRA_DEMO = {body};\n"
