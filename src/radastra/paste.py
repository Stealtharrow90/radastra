"""Coller une réponse de Claude dans la fenêtre (section 26, décision 33).

La personne colle dans « À valider » une réponse de Claude qui contient des
notes entre deux marqueurs. Chaque bloc passe par les mêmes contrôles que
`memory_write` (section 17) et devient une proposition de la boîte. Rien
n'entre dans le coffre : il faut ensuite « Garder » chaque proposition.

Le texte collé doit être traité comme écrit par un attaquant : Claude a pu
lire une page piégée. Il n'est jamais lu comme du YAML ni interprété.
"""

from datetime import datetime

import frontmatter

from radastra.config import Config
from radastra.i18n import t
from radastra.inbox import (
    MAX_FILE_BYTES,
    MAX_PENDING,
    ProposalRefused,
    _WRITE_LOCK,
    count_pending,
    deposit,
    inbox_dir,
    prepare,
)
from radastra.sensitive import find_sensitive
from radastra.validate import title_taken

START = "=== RADASTRA NOTE ==="
END = "=== END ==="
SEPARATOR = "---"
KEYS = ("title", "domain", "summary", "tags")
MAX_PASTE = 1_000_000  # caractères (C10)

# Origine écrite dans l'en-tête, dans la langue du coffre (C8).
SOURCE = {"fr": "collé dans la fenêtre Radastra", "en": "pasted into the Radastra window"}


class BlockRefused(Exception):
    """Bloc mal formé ; le message est déjà traduit."""


def split_blocks(text: str) -> list[list[str] | None]:
    """Lignes de chaque bloc, dans l'ordre ; None pour un bloc sans marqueur de fin (C1, C4)."""
    blocks: list[list[str] | None] = []
    current: list[str] | None = None
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        marker = line.strip()
        if marker == START:
            if current is not None:  # nouveau début avant la fin : le bloc précédent est incomplet
                blocks.append(None)
            current = []
        elif marker == END and current is not None:
            blocks.append(current)
            current = None
        elif current is not None:
            current.append(line)
    if current is not None:
        blocks.append(None)
    return blocks


def read_block(lines: list[str]) -> dict:
    """En-tête `clé: valeur` puis texte (C2, C3) ; lève BlockRefused si l'en-tête est mal formé."""
    fields: dict[str, str] = {}
    for index, line in enumerate(lines):
        if line.strip() == SEPARATOR:
            body = "\n".join(lines[index + 1:])
            break
        if not line.strip():
            continue
        key, colon, value = line.partition(":")
        if not colon:
            raise BlockRefused(t("paste.bad_header"))
        key = key.strip().casefold()
        if key not in KEYS:
            continue  # clé inconnue : ignorée
        if key in fields:
            raise BlockRefused(t("paste.bad_header"))
        fields[key] = value.strip()
    else:
        raise BlockRefused(t("paste.bad_header"))  # pas de ligne « --- »
    tags = [tag.strip().lstrip("#").strip() for tag in fields.get("tags", "").strip("[]").split(",")]
    return {
        "title": fields.get("title", ""),
        "domain": fields.get("domain", "").lower(),
        "summary": fields.get("summary", ""),
        "tags": [tag for tag in tags if tag],
        "body": body,
    }


def _guess_title(lines: list[str]) -> str:
    """Première ligne `title:` du bloc, avant le séparateur ; "" s'il n'y en a pas."""
    for line in lines:
        if line.strip() == SEPARATOR:
            break
        key, colon, value = line.partition(":")
        if colon and key.strip().casefold() == "title":
            return value.strip()[:120]
    return ""


def _fingerprint(title: object, content: str) -> tuple[str, str]:
    """Ce qui fait un doublon (C6) : le titre sans majuscules et le texte sous l'en-tête.

    La ligne « # <titre> » qu'écrit Radastra suit le titre : ses majuscules sont ignorées aussi.
    """
    first, newline, rest = content.strip().partition("\n")
    if first.startswith("# "):
        first = first.casefold()
    return str(title).casefold(), first + newline + rest


def _pending_fingerprints(inbox) -> set[tuple[str, str]]:
    """Empreintes des propositions déjà en attente ; un fichier illisible est simplement ignoré."""
    seen = set()
    for path in inbox.glob("*.md"):
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
                continue
            post = frontmatter.loads(path.read_bytes().decode("utf-8-sig"))
            if isinstance(post.metadata, dict):
                seen.add(_fingerprint(post.metadata.get("title"), post.content))
        except Exception:
            continue
    return seen


def _source(config: Config, now: datetime) -> str:
    from radastra.choose_vault import vault_language

    language = vault_language(config.vault_path) or "fr"
    return f"{SOURCE.get(language, SOURCE['fr'])} ({now:%Y-%m-%d})"


def paste_proposals(config: Config, text: object, now: datetime | None = None) -> dict:
    """Dépose dans la boîte les notes d'une réponse de Claude collée dans la fenêtre (C1 à C11).

    Renvoie {"status": "none"} (aucun bloc), {"status": "too_long"},
    {"status": "too_many", "count", "free"} (rien n'est écrit), ou
    {"status": "done" | "failed", "added", "skipped", "refused", "sensitive"} ;
    `refused` : liste de {"block", "title", "message"}. « failed » : la boîte
    est indisponible ou une écriture a échoué ; `added` dit ce qui a été déposé avant.
    """
    if not isinstance(text, str) or len(text) > MAX_PASTE:
        return {"status": "too_long"}
    blocks = split_blocks(text)
    if not blocks:
        return {"status": "none"}
    now = now or datetime.now().astimezone()
    source = _source(config, now)

    ready = []  # (stem, data, empreinte, alerte secrets)
    refused = []
    for number, lines in enumerate(blocks, start=1):
        title = ""
        try:
            if lines is None:
                raise BlockRefused(t("paste.unterminated"))
            title = _guess_title(lines)  # pour le compte rendu, même si l'en-tête est refusé (C5)
            note = read_block(lines)
            title = note["title"]
            stem, data = prepare(note["title"], note["summary"], note["body"], note["domain"], note["tags"],
                                 now, source)
        except (BlockRefused, ProposalRefused) as error:
            refused.append({"block": number, "title": title, "message": str(error)})
            continue
        post = frontmatter.loads(data.decode("utf-8"))
        if title_taken(config, post.metadata["title"]):  # déjà une note : « Garder » la refuserait (V4)
            refused.append({"block": number, "title": post.metadata["title"], "message": t("paste.title_taken")})
            continue
        sensitive = bool(find_sensitive({"title": post.metadata.get("title"), "summary": note["summary"],
                                         "tags": note["tags"], "body": post.content}))
        ready.append((stem, data, _fingerprint(post.metadata.get("title"), post.content), sensitive))

    result = {"status": "done", "added": 0, "skipped": 0, "refused": refused, "sensitive": 0}
    with _WRITE_LOCK:  # comptage et dépôt d'un bloc, comme W8 (C7)
        try:
            inbox = inbox_dir(config)
        except ProposalRefused:
            result["status"] = "failed"
            return result
        seen = _pending_fingerprints(inbox)
        fresh = []
        for item in ready:
            if item[2] in seen:  # déjà en attente, ou déjà plus haut dans ce collage (C6)
                result["skipped"] += 1
                continue
            seen.add(item[2])
            fresh.append(item)
        free = max(0, MAX_PENDING - count_pending(inbox))
        if len(fresh) > free:
            return {"status": "too_many", "count": len(fresh), "free": free}
        for stem, data, _, sensitive in fresh:
            try:
                deposit(inbox, stem, data)
            except ProposalRefused:  # disque plein, chemin trop long… : on s'arrête là (C11)
                result["status"] = "failed"
                break
            result["added"] += 1
            result["sensitive"] += sensitive
    return result
