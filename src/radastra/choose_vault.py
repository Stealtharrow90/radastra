"""Choisir son coffre depuis la fenêtre (section 24, décision 32) : vérifier, préparer, configurer.

Le dossier vient toujours du sélecteur de dossiers du système, ouvert par
Python : jamais d'un chemin envoyé par la page. Trois cas :

- un dossier qui contient déjà des notes Markdown : utilisé tel quel ;
- un dossier vide : la personne peut y faire copier le coffre de départ ;
- un dossier non vide sans aucune note : utilisé seulement après confirmation.

La configuration n'est modifiée qu'aux lignes du chemin (et des dossiers
système, quand la langue du coffre est reconnue) : les commentaires et les
autres réglages restent tels quels. Une copie `config.toml.bak` est faite
avant ; si la configuration écrite ne se relit pas, l'ancienne est remise.
"""

import json
import re
from pathlib import Path

from radastra.example import FOLDERS, is_example_copy

# Dans le paquet : installé avec Radastra depuis PyPI (J9).
STARTER_ROOT = Path(__file__).resolve().parent / "starter_vault"

# Au-delà, on arrête de chercher une note : un très gros dossier (disque entier) ne bloque pas la fenêtre.
SCAN_LIMIT = 5000

EMPTY, NOTES, NO_NOTES = "empty", "notes", "no_notes"


def vault_language(folder: Path) -> str | None:
    """Langue d'un coffre Radastra, d'après son dossier système (J4) ; None si aucun n'est reconnu."""
    for language, (system, _inbox, _templates) in FOLDERS.items():
        if (folder / system).is_dir():
            return language
    return None


def folder_state(folder: Path) -> str:
    """« empty » (rien de visible), « notes » (au moins une note .md) ou « no_notes » (J2, J3)."""
    visible = [p for p in folder.iterdir() if not p.name.startswith(".")]
    if not visible:
        return EMPTY
    for count, path in enumerate(folder.rglob("*.md")):
        if count >= SCAN_LIMIT:
            break
        if not any(part.startswith(".") for part in path.relative_to(folder).parts):
            return NOTES
    return NO_NOTES


def refusal(folder: Path, home: Path | None) -> str | None:
    """Raison de refuser un dossier, sinon None (J5).

    Refusés : la racine d'un disque, le dossier de Radastra, ce qu'il contient
    (la copie de l'exemple en premier) et tout dossier qui le contient (le coffre
    engloberait la configuration).
    """
    folder = folder.resolve()
    if not folder.is_dir():
        return "missing"
    if folder.parent == folder:
        return "root"
    if home is not None:
        home = home.resolve()
        if folder == home or home in folder.parents or folder in home.parents:
            return "radastra"
    if is_example_copy(folder):  # une copie de l'exemple rangée ailleurs que dans ce dossier de Radastra
        return "radastra"
    return None


def copy_starter(folder: Path, language: str, root: Path = STARTER_ROOT) -> None:
    """Copie le coffre de départ dans un dossier vide (J3) ; jamais par-dessus un fichier existant."""
    if folder_state(folder) != EMPTY:
        raise FileExistsError(folder)
    source = root / language
    for path in sorted(source.rglob("*")):
        if path.is_file():
            destination = folder / path.relative_to(source)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as file:  # « x » : échoue plutôt que d'écraser
                file.write(path.read_bytes())


# --- Configuration ---------------------------------------------------------------------------------

SECTION = re.compile(r"^\s*\[\s*([^\]\s]+)\s*\]\s*(#.*)?$")


def _toml_string(value: str) -> str:
    """Chaîne TOML entre guillemets ; JSON échappe \\ et " de la même façon."""
    return json.dumps(value, ensure_ascii=False)


def _set_keys(text: str, section: str, values: dict[str, str]) -> str:
    """Remplace (ou ajoute) des clés d'une section TOML, sans toucher au reste du texte."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if (m := SECTION.match(line)) and m.group(1) == section), None)
    if start is None:
        if re.search(rf"^\s*{re.escape(section)}\s*=", text, re.MULTILINE):
            raise ValueError(section)  # table écrite en ligne : trop risqué de la réécrire
        block = [f"[{section}]"] + [f"{key} = {_toml_string(value)}" for key, value in values.items()]
        return "\n".join(lines + ([""] if lines and lines[-1].strip() else []) + block) + "\n"
    end = next((i for i in range(start + 1, len(lines)) if SECTION.match(lines[i])), len(lines))
    missing = dict(values)
    for i in range(start + 1, end):
        found = re.match(r"^(\s*)([A-Za-z0-9_-]+)\s*=", lines[i])
        if found and found.group(2) in missing:
            lines[i] = f"{found.group(1)}{found.group(2)} = {_toml_string(missing.pop(found.group(2)))}"
    lines[start + 1:start + 1] = [f"{key} = {_toml_string(value)}" for key, value in missing.items()]
    return "\n".join(lines) + "\n"


def vault_settings(folder: Path, language: str | None) -> dict[str, str]:
    """Réglages [vault] à écrire : le chemin, et les dossiers système si la langue est connue (J4)."""
    values = {"path": folder.resolve().as_posix()}
    if language is not None:
        system, inbox, templates = FOLDERS[language]
        values.update(system_folder=system, inbox_folder=inbox, templates_folder="/".join(templates))
    return values


def write_vault(config_path: Path, folder: Path, language: str | None):
    """Écrit le coffre choisi dans la configuration, puis la relit (J6, J7, J8).

    Renvoie la configuration relue. En cas d'échec, l'ancienne configuration est
    remise telle quelle et l'erreur remonte.
    """
    from radastra.config import load_config

    values = vault_settings(folder, language)
    old = config_path.read_bytes() if config_path.is_file() else None
    if old is None:
        text = 'language = "auto"\n'
    else:
        text = old.decode("utf-8")
        backup = config_path.with_name(config_path.name + ".bak")
        backup.write_bytes(old)  # J7 : avant toute écriture
    new = _set_keys(text, "vault", values)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = config_path.with_name(config_path.name + ".tmp")
    temporary.write_bytes(new.encode("utf-8"))
    temporary.replace(config_path)
    try:
        return load_config(config_path)
    except Exception:
        if old is None:
            config_path.unlink(missing_ok=True)
        else:
            config_path.write_bytes(old)
        raise
