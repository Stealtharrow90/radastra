"""Lecture et modification d'une note dans la fenêtre galaxie (section 22, E41 et E43).

La page ne choisit jamais un fichier : elle donne l'identifiant d'une étoile,
et Python ne répond que si cette note fait partie de la galaxie qu'il a
lui-même construite (mêmes notes que `get_graph()`). Le texte part vers la page
comme du texte, jamais comme du HTML (E7).

Écriture (E43) : seulement le texte d'une note qui existe déjà, jamais son
en-tête (sauf la date `updated`), et seulement si le fichier n'a pas changé
depuis son ouverture dans la fenêtre.
"""

import hashlib
import json
import os
import re
import threading
from dataclasses import replace
from datetime import date
from pathlib import Path

import frontmatter

from radastra import vault
from radastra.config import Config
from radastra.index import get_index

MAX_PATH = 500  # identifiant d'étoile plus long : refusé sans rien lire
MAX_BODY = 200_000  # caractères ; au-delà, le début seulement, signalé à la page

# En-tête YAML complet, avec les lignes vides qui le suivent : recopié tel quel.
HEADER = re.compile(r"---\n(?:.*?\n)?---[ \t]*\n\n*", re.DOTALL)
SUMMARY = re.compile(r"^summary:[^\n]*$", re.MULTILINE)
UPDATED = re.compile(r"^updated:[^\n]*$", re.MULTILINE)

_SAVE_LOCK = threading.Lock()  # deux enregistrements ne se croisent jamais


def galaxy_paths(config: Config) -> set[str]:
    """Chemins des notes de la galaxie. Relit le coffre : à appeler une seule fois par écran."""
    notes, _ = get_index(replace(config, visible_domains=None)).graph()  # E1 : mode local, comme la galaxie
    return {note["path"] for note in notes}


def galaxy_file(config: Config, path: object, known: set[str] | None = None) -> Path | None:
    """Fichier d'une note de la galaxie, ou None pour tout le reste.

    `known` : chemins déjà lus par galaxy_paths.
    """
    if not isinstance(path, str) or not 0 < len(path) <= MAX_PATH:
        return None
    config = replace(config, visible_domains=None)
    if path not in (galaxy_paths(config) if known is None else known):
        return None
    try:
        return vault.note_file(config, path)  # passe encore par is_allowed
    except (vault.NoteNotFound, OSError):
        return None


def version_of(data: bytes) -> str:
    """Empreinte du fichier tel qu'il est sur le disque (E43)."""
    return hashlib.sha256(data).hexdigest()


def split_note(text: str) -> tuple[str, str] | None:
    """(en-tête recopié tel quel, texte) ; None si l'en-tête est illisible."""
    if not text.startswith("---"):
        return "", text  # note sans en-tête
    found = HEADER.match(text)
    if not found:
        return None
    try:
        frontmatter.loads(text)
    except Exception:
        return None
    return found.group(0), text[found.end():]


def _properties(header: str) -> dict:
    metadata = frontmatter.loads(header).metadata
    return {key: value for key, value in metadata.items() if key != "summary"}


def replace_summary(header: str, summary: str) -> str | None:
    """En-tête avec ce résumé ; None si on ne peut pas le remplacer sans risque (Z3).

    Un résumé YAML peut tenir sur plusieurs lignes de bien des façons : le résultat
    est donc relu, et refusé si autre chose que le résumé a changé.
    """
    if len(SUMMARY.findall(header)) != 1:
        return None
    # Une chaîne JSON est aussi une chaîne YAML entre guillemets.
    line = "summary: " + json.dumps(summary, ensure_ascii=False)
    new = SUMMARY.sub(lambda _: line, header)
    try:
        if frontmatter.loads(new).metadata.get("summary") != summary or _properties(new) != _properties(header):
            return None
    except Exception:  # suite de l'ancien résumé restée seule : en-tête cassé
        return None
    return new


def decode_note(data: bytes) -> str:
    """Comme vault._read : BOM retiré, fins de ligne ramenées à « \\n »."""
    return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")


def note_text(config: Config, path: object) -> dict:
    """Texte d'une note de la galaxie, sans ses propriétés YAML.

    Renvoie {"found": False} pour tout ce qui n'est pas une note de la galaxie :
    pas une chaîne, trop long, inconnu, ou disparu depuis l'ouverture.
    `version` sert à refuser un enregistrement si le fichier a changé (E43) ;
    `editable` est faux pour une note trop longue ou à l'en-tête illisible.
    """
    missing = {"found": False}
    file = galaxy_file(config, path)
    if file is None:
        return missing
    try:
        data = file.read_bytes()
        text = decode_note(data)
    except (OSError, UnicodeDecodeError):
        return missing
    parts = split_note(text)
    try:
        body = frontmatter.loads(text).content
    except Exception:  # en-tête cassé : la note entière, telle quelle
        body = text
    truncated = len(body) > MAX_BODY
    return {
        "found": True, "path": path, "body": body[:MAX_BODY], "truncated": truncated,
        "version": version_of(data), "editable": parts is not None and not truncated and not file.is_symlink(),
    }


def save_note(config: Config, path: object, body: object, version: object, today: date | None = None,
              summary: str | None = None) -> dict:
    """Remplace le texte d'une note de la galaxie (E43).

    `summary` : nouveau résumé, seulement pour une modification proposée (Z7).
    Renvoie {"saved": True, "version", "updated"} ou {"saved": False, "reason"},
    avec `reason` parmi `missing` (pas une note de la galaxie), `refused`
    (texte ou note non modifiable), `changed` (fichier modifié depuis
    l'ouverture) et `failed` (le disque a refusé l'écriture).
    """
    if not isinstance(body, str) or len(body) > MAX_BODY or not isinstance(version, str):
        return {"saved": False, "reason": "refused"}
    file = galaxy_file(config, path)
    if file is None:
        return {"saved": False, "reason": "missing"}
    if file.is_symlink():
        return {"saved": False, "reason": "refused"}
    day = (today or date.today()).isoformat()
    with _SAVE_LOCK:
        try:
            data = file.read_bytes()
            text = decode_note(data)
        except (OSError, UnicodeDecodeError):
            return {"saved": False, "reason": "missing"}
        if version_of(data) != version:
            return {"saved": False, "reason": "changed"}
        parts = split_note(text)
        if parts is None:
            return {"saved": False, "reason": "refused"}
        header, _ = parts
        updated = None
        if len(UPDATED.findall(header)) == 1:  # une seule date : on la change ; sinon on n'y touche pas
            header = UPDATED.sub(f"updated: {day}", header)
            updated = day
        if summary is not None:
            header = replace_summary(header, summary)
            if header is None:
                return {"saved": False, "reason": "refused"}
        clean = body.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
        new = (header + clean + "\n").encode("utf-8") if clean else header.encode("utf-8")
        temporary = file.with_name(f".{file.name}.radastra-tmp")
        try:
            temporary.write_bytes(new)
            os.replace(temporary, file)  # d'un seul coup : jamais une note à moitié écrite
        except OSError:
            temporary.unlink(missing_ok=True)
            return {"saved": False, "reason": "failed"}
    return {"saved": True, "version": version_of(new), "updated": updated}
