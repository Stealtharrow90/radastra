"""Accès en lecture seule aux notes du coffre."""

import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import frontmatter

from radastra.config import Config


class NoteNotFound(Exception):
    """Note absente ou interdite ; on ne dit jamais laquelle des deux."""


@dataclass(frozen=True)
class NoteSummary:
    """Une ligne du sommaire : de quoi choisir quelle note lire."""

    path: str  # chemin relatif au coffre, avec des « / »
    title: str
    domain: str
    summary: str


@dataclass(frozen=True)
class SearchHit:
    """Une note qui contient le texte cherché, avec la ligne trouvée."""

    path: str
    title: str
    line: str


def is_allowed(config: Config, path: Path) -> bool:
    """Vrai si `path` désigne un fichier que Radastra a le droit de servir.

    C'est le garde-fou de sécurité du serveur : tout chemin demandé par Claude
    passe par ici avant d'être lu.
    """
    resolved = path.resolve()
    if not resolved.is_relative_to(config.vault_path):
        return False
    # Comparaison sans majuscules : sur macOS, « _A_VALIDER » ouvre le dossier
    # « _a_valider » sans que resolve() corrige l'écriture du nom.
    parents = resolved.relative_to(config.vault_path).parts[:-1]
    folders = {folder.casefold() for folder in parents}
    blocked = {name.casefold() for name in config.excluded | {config.inbox_folder}}
    if not folders.isdisjoint(blocked):
        return False
    # Modèles d'Obsidian : comparé sur le chemin complet depuis la racine du
    # coffre, pour ne pas bloquer un « modeles » rangé dans un domaine (M1 à M3).
    templates = tuple(folder.casefold() for folder in config.templates_folder)
    if templates and tuple(f.casefold() for f in parents[: len(templates)]) == templates:
        return False
    # Mode distant : le premier dossier doit être un domaine visible (V3 à V7).
    # Une note à la racine du coffre n'a pas de dossier : elle est refusée.
    if config.visible_domains is not None:
        visible = {name.casefold() for name in config.visible_domains}
        return bool(parents) and parents[0].casefold() in visible
    return True


def iter_notes(config: Config) -> Iterator[Path]:
    """Toutes les notes .md du coffre que Radastra a le droit de servir, triées."""
    for path in sorted(config.vault_path.rglob("*.md")):
        if is_allowed(config, path):
            yield path


def _relative(config: Config, path: Path) -> str:
    return path.resolve().relative_to(config.vault_path).as_posix()


def _read(path: Path) -> str:
    """Texte d'une note : BOM retiré, fins de ligne ramenées à « \\n » (cas F2)."""
    return path.read_text(encoding="utf-8-sig")


def _metadata(text: str) -> dict:
    """Propriétés YAML de la note ; un en-tête cassé ne doit pas tout bloquer."""
    try:
        return frontmatter.loads(text).metadata
    except Exception:
        return {}


def list_notes(config: Config) -> list[NoteSummary]:
    """Sommaire du coffre : chemin, titre, domaine et résumé de chaque note."""
    result = []
    for path in iter_notes(config):
        meta = _metadata(_read(path))
        result.append(
            NoteSummary(
                path=_relative(config, path),
                title=str(meta.get("title") or path.stem),
                domain=str(meta.get("domain") or ""),
                summary=str(meta.get("summary") or ""),
            )
        )
    return result


def note_file(config: Config, relative_path: str) -> Path:
    """Fichier d'une note autorisée, désignée par son chemin relatif au coffre."""
    # PurePosixPath accepte les « / » envoyés par Claude, même sous Windows.
    path = config.vault_path.joinpath(*PurePosixPath(relative_path).parts)
    if path.suffix != ".md" or not path.is_file() or not is_allowed(config, path):
        raise NoteNotFound(relative_path)
    return path


def read_note(config: Config, relative_path: str) -> str:
    """Contenu complet d'une note, désignée par son chemin relatif au coffre."""
    return _read(note_file(config, relative_path))


def _fold(text: str) -> str:
    """Texte sans majuscules ni accents : « Noyé » -> « noye »."""
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def matches(query: str, line: str) -> bool:
    """Vrai si tous les mots de `query` apparaissent dans `line`, dans n'importe quel ordre.

    Insensible aux majuscules et aux accents. Une recherche vide ne trouve rien.
    """
    words = _fold(query).split()
    folded = _fold(line)
    return bool(words) and all(word in folded for word in words)


def search_notes(config: Config, query: str, limit: int = 20) -> list[SearchHit]:
    """Notes contenant tous les mots de `query`, classées par pertinence (section 21).

    Passe par l'index en mémoire (FTS5) ; une ligne par note, celle qui contient
    le plus de mots cherchés.
    """
    from radastra.index import get_index  # import tardif : index.py importe ce module

    return get_index(config).search(query)[:limit]
