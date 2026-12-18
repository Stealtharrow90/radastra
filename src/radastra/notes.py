"""Lecture des notes pour le contrôle et l'index (sections 19 et 21).

Une seule façon de lire une note, partagée par `radastra --lint` et l'index en
mémoire : en-tête YAML, liens du texte et des propriétés, résolution des liens
comme Obsidian. Rien n'est écrit ici.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import yaml

from radastra import vault
from radastra.config import Config

HEADER = re.compile(r"---[ \t]*\n(.*?)\n?---[ \t]*(?:\n|$)", re.DOTALL)
FENCE = re.compile(r"\s*(```|~~~)")
INLINE_CODE = re.compile(r"`[^`\n]*`")
WIKILINK = re.compile(r"!?\[\[([^\[\]\n]+?)\]\]")


@dataclass
class Note:
    """Ce qu'on retient d'une note lue."""

    path: str  # relatif au coffre, avec des « / »
    parts: tuple[str, ...]
    meta: dict = field(default_factory=dict)
    # "" si tout va bien ; sinon "unreadable", "no_header" ou "bad_header" (H9).
    error: str = ""
    text: str = ""
    links: list[tuple[str, str | None]] = field(default_factory=list)  # (cible, propriété)

    @property
    def header_ok(self) -> bool:
        return self.error == ""

    @property
    def folder(self) -> str:
        """Dossier de domaine : premier dossier du chemin ; vide à la racine."""
        return self.parts[0] if len(self.parts) > 1 else ""

    @property
    def title(self) -> str:
        return str(self.meta.get("title") or Path(self.path).stem)


def normalize(text: str) -> str:
    """Forme comparable d'un nom : NFC et sans majuscules (H4, cas F5 et L7)."""
    return unicodedata.normalize("NFC", text).casefold()


def near(text: str) -> str:
    """Forme approchée d'un nom : sans accents, une seule apostrophe (H5)."""
    return vault._fold(text.replace("’", "'"))


def link_target(raw: str) -> str:
    """Cible d'un lien : avant « | », puis avant « # » ; vide = la note elle-même (H3)."""
    return raw.split("|")[0].split("#")[0].strip()


def body_links(body: str) -> list[str]:
    """Liens du texte, hors blocs de code et code en ligne (L5, L6)."""
    links, in_code = [], False
    for line in body.splitlines():
        if FENCE.match(line):
            in_code = not in_code
            continue
        if not in_code:
            links += WIKILINK.findall(INLINE_CODE.sub("", line))
    return links


def property_links(value: object) -> list[str]:
    """Liens contenus dans une valeur de propriété, même dans une liste (P8)."""
    if isinstance(value, str):
        return WIKILINK.findall(value)
    if isinstance(value, list):
        return [link for item in value for link in property_links(item)]
    if isinstance(value, dict):
        return [link for item in value.values() for link in property_links(item)]
    return []


def parse_note(config: Config, path: Path) -> Note:
    """Lit une note ; jamais d'exception : les défauts sont notés dans `error` (H9, X3)."""
    relative = path.resolve().relative_to(config.vault_path)
    note = Note(relative.as_posix(), relative.parts)
    try:
        note.text = path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError):
        note.error = "unreadable"
        return note
    match = HEADER.match(note.text)
    body = note.text[match.end():] if match else note.text
    if not match:
        note.error = "no_header"
    else:
        try:
            meta = yaml.safe_load(match.group(1))
        except yaml.YAMLError:
            meta = None
        if meta is None and match.group(1).strip() == "":
            meta = {}
        if isinstance(meta, dict):
            note.meta = {str(key): value for key, value in meta.items()}
        else:
            note.error = "bad_header"
    links = [(link_target(raw), None) for raw in body_links(body)]
    for key, value in note.meta.items():
        links += [(link_target(raw), key) for raw in property_links(value)]
    note.links = [(target, key) for target, key in links if target]
    return note


def all_files(config: Config) -> list[str]:
    """Fichiers qu'un lien peut viser : tout le coffre hors dossiers exclus (H2)."""
    excluded = {normalize(name) for name in config.excluded}
    result = []
    for path in config.vault_path.rglob("*"):
        relative = path.relative_to(config.vault_path)
        if path.is_file() and not any(normalize(part) in excluded for part in relative.parts):
            result.append(relative.as_posix())
    return sorted(result)


def resolve(target: str, files: list[str], form=normalize) -> list[str]:
    """Fichiers visés par une cible de lien ; zéro = cassé, plusieurs = ambigu (H4).

    `form` ramène les noms à une forme comparable : `normalize` pour la vraie
    résolution, `near` pour chercher une note proche d'un lien cassé.
    """
    wanted = form(target.replace("\\", "/").lstrip("/"))
    return [
        path
        for path in files
        if (key := form(path)) in (wanted, wanted + ".md")
        or key.endswith(("/" + wanted, "/" + wanted + ".md"))
    ]


def isolated(source_folder: str, target: str, config: Config) -> bool:
    """Vrai si la cible est dans un autre domaine du même groupe cloisonné (H14, X10)."""
    parts = target.split("/")
    if not source_folder or len(parts) < 2:
        return False
    a, b = normalize(source_folder), normalize(parts[0])
    return a != b and any(a in group and b in group for group in config.isolation)


def as_date(value: object) -> date | None:
    """Date d'une propriété : date YAML, ou texte AAAA-MM-JJ ; None sinon."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None
