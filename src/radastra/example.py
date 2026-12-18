"""Coffre d'exemple (section 23, décision 32) : les notes de Camille, une personne inventée.

Le coffre est écrit avec des dates réelles, autour d'une date de référence
(fichier `example_vault/example.toml`). Pour garder les couleurs d'âge de la
galaxie, toute copie décale ces dates jusqu'à aujourd'hui : une note « vieille
de 200 jours » le reste, quel que soit le jour où on ouvre l'exemple.

Les lectures de Claude affichées sur l'exemple sont inventées : elles viennent
du même fichier, datées « il y a n minutes », jamais du vrai journal.
"""

import re
import tomllib
from datetime import date, timedelta
from pathlib import Path

# Dans le paquet : installé avec Radastra depuis PyPI (K13).
EXAMPLE_ROOT = Path(__file__).resolve().parent / "example_vault"
MANIFEST = "example.toml"
ISO_DAY = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")


def manifest(root: Path = EXAMPLE_ROOT) -> dict:
    """Contenu de example.toml : date de référence et lectures inventées par langue."""
    with (root / MANIFEST).open("rb") as file:
        return tomllib.load(file)


def reference_date(root: Path = EXAMPLE_ROOT) -> date:
    return manifest(root)["reference_date"]


def shift_text(text: str, days: int) -> str:
    """Décale de `days` jours chaque date AAAA-MM-JJ du texte (en-tête, journal, nom de proposition).

    Une suite de chiffres qui n'est pas une vraie date (2026-13-45) est laissée telle quelle.
    """
    if days == 0:
        return text

    def move(found: re.Match) -> str:
        try:
            day = date(int(found.group(1)), int(found.group(2)), int(found.group(3)))
        except ValueError:
            return found.group(0)
        return (day + timedelta(days=days)).isoformat()

    return ISO_DAY.sub(move, text)


def example_reads(language: str, root: Path = EXAMPLE_ROOT) -> list[dict]:
    """Lectures inventées du coffre d'exemple : chemin, mode, tokens, il y a combien de minutes."""
    return [dict(item) for item in manifest(root).get("reads", {}).get(language, [])]


# --- Copie de l'exemple sur le PC (premier lancement, K9 à K12) ------------------------------------

# Dossiers système de chaque langue, comme pour le coffre de départ (section 14).
FOLDERS = {
    "fr": ("_systeme", "_a_valider", ("_systeme", "modeles")),
    "en": ("_system", "_inbox", ("_system", "templates")),
}
COPY_FOLDER = "exemple"  # à côté du fichier de configuration
MARKER = ".radastra-exemple"  # présent seulement dans une copie faite par Radastra


def example_language(language: str) -> str:
    """Coffre d'exemple à ouvrir : Camille (fr) pour une interface en français, sinon Alex (en)."""
    return "fr" if language.lower().startswith("fr") else "en"


def copy_path(home: Path, language: str) -> Path:
    """Emplacement de la copie : <dossier de Radastra>/exemple/<langue>."""
    return home / COPY_FOLDER / language


def is_example_copy(folder: Path) -> bool:
    return (folder / MARKER).is_file()


def make_copy(home: Path, language: str, today: date | None = None, root: Path = EXAMPLE_ROOT) -> Path:
    """Copie le coffre d'exemple, dates décalées jusqu'à aujourd'hui (K4, K9) ; ne touche pas une copie existante."""
    target = copy_path(home, language)
    if is_example_copy(target):
        return target
    if target.exists():
        # Un dossier sans marqueur n'a pas été fait par Radastra : on ne l'écrase jamais (K11).
        raise FileExistsError(target)
    days = ((today or date.today()) - reference_date(root)).days
    source = root / language
    temporary = target.with_name(target.name + ".tmp")
    if temporary.exists() and (temporary / MARKER).is_file():
        _remove_copy(temporary)
    for path in sorted(source.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(source)
        destination = temporary / shift_text(relative.as_posix(), days)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".md":
            destination.write_bytes(shift_text(path.read_text(encoding="utf-8"), days).encode("utf-8"))
        else:
            destination.write_bytes(path.read_bytes())
    (temporary / MARKER).write_text(f"{language} {date.today().isoformat()}\n", encoding="utf-8")
    temporary.replace(target)  # d'un coup : jamais de copie à moitié faite
    return target


def _remove_copy(folder: Path) -> None:
    """Efface une copie de l'exemple, seulement si elle porte le marqueur (K11)."""
    import shutil

    if not is_example_copy(folder):
        raise FileExistsError(folder)
    shutil.rmtree(folder)


def reset_copy(home: Path, language: str, today: date | None = None, root: Path = EXAMPLE_ROOT) -> Path:
    """Remet la copie à neuf : efface la copie marquée, puis recopie (K10)."""
    target = copy_path(home, language)
    if target.exists():
        _remove_copy(target)
    return make_copy(home, language, today, root)


def copy_config(home: Path, language: str, interface: str = "auto"):
    """Configuration de la fenêtre sur la copie : jamais les vraies lectures ni la mesure (K12)."""
    from radastra.config import Config

    folder = copy_path(home, language)
    system, inbox, templates = FOLDERS[language]
    domains = frozenset(p.name for p in folder.iterdir() if p.is_dir() and not p.name.startswith((".", "_")))
    return Config(vault_path=folder.resolve(), system_folder=system, inbox_folder=inbox, templates_folder=templates,
                  language=interface, known_domains=domains, ui_storage=home / "fenetre")


def reads_now(language: str, now=None, root: Path = EXAMPLE_ROOT) -> dict:
    """Lectures inventées, au format de la fenêtre (E38), datées « il y a n minutes » (K5)."""
    from datetime import datetime

    moment = now or datetime.now().astimezone()
    items = [
        {"path": item["path"], "mode": item["mode"], "tokens": item["tokens"],
         "time": (moment - timedelta(minutes=item["ago_minutes"])).isoformat(timespec="seconds")}
        for item in sorted(example_reads(language, root), key=lambda item: item["ago_minutes"])
    ]
    return {"enabled": True, "items": items, "window_minutes": 120}
