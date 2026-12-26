"""Modifications proposées sur une note existante (section 32).

Une mémoire vieillit : le rythme change, un projet se termine. L'assistant peut
proposer de remplacer un passage d'une note, ou son résumé. Il ne modifie rien :
la proposition attend dans la boîte à valider, la fenêtre montre l'avant et
l'après, et seul « Appliquer » écrit la note.

Le passage est désigné par son texte exact, qui doit être unique dans la note :
si la note a changé entre-temps à cet endroit, la modification ne s'applique plus.
"""

from datetime import date, datetime
from pathlib import Path, PurePosixPath

import frontmatter
import yaml

from radastra import inbox, vault
from radastra.config import Config
from radastra.i18n import t
from radastra.inbox import MAX_BODY, MAX_FILE_BYTES, MAX_PENDING, ProposalRefused
from radastra.ui import reader

CONTEXT = 2  # lignes inchangées montrées avant et après
FIELDS = ("path", "old", "new", "old_summary", "new_summary")


def _lines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _load(file: Path) -> tuple[bytes, str, str]:
    """(octets, en-tête, texte) d'une note modifiable ; ValueError sinon."""
    if file.is_symlink():
        raise ValueError("link")
    data = file.read_bytes()
    parts = reader.split_note(reader.decode_note(data))
    if parts is None:
        raise ValueError("header")
    return data, *parts


def _summary(header: str) -> str | None:
    """Résumé actuel, seulement si on peut le remplacer sans toucher au reste."""
    if reader.replace_summary(header, "x") is None:
        return None
    value = frontmatter.loads(header).metadata.get("summary")
    return value if isinstance(value, str) else None


def _galaxy_path(config: Config, file: Path) -> str:
    """Chemin de la note tel que la galaxie l'écrit ; ValueError si elle n'y est pas (Z4).

    L'assistant peut l'avoir écrit avec d'autres majuscules, un « .. » ou d'autres accents.
    """
    known = reader.galaxy_paths(config)
    path = file.resolve().relative_to(config.vault_path.resolve()).as_posix()
    if path in known:
        return path
    for other in known:
        if other.casefold().endswith(file.suffix) and (config.vault_path / other).samefile(file):
            return other
    raise ValueError("path")


def propose_change(config: Config, path: str, reason: str, old_text: str = "", new_text: str = "",
                   new_summary: str = "", now: datetime | None = None, local: bool = False) -> str:
    """Dépose une modification proposée ; renvoie le nom du fichier créé (Z1 à Z4)."""
    now = now or datetime.now().astimezone()
    old, new = _lines(old_text), _lines(new_text)
    try:
        file = vault.note_file(config, path)
        _, header, body = _load(file)
        target = _galaxy_path(config, file)
    except (vault.NoteNotFound, OSError, ValueError) as error:  # absente et interdite : même réponse
        raise ProposalRefused(t("note.not_found", path=path)) from error
    inbox.check_fields(reason, new, "", [])
    if len(old) > MAX_BODY:
        raise ProposalRefused(t("inbox.body_too_long", maximum=MAX_BODY))
    if not old.strip() and (old or new or not new_summary):
        raise ProposalRefused(t("change.nothing"))
    if old and body.count(old) != 1:
        raise ProposalRefused(t("change.many" if old in body else "change.absent"))
    if len(body) - len(old) + len(new) > reader.MAX_BODY:
        raise ProposalRefused(t("change.too_long"))
    change = {"path": target, "old": old, "new": new,
              "old_summary": "", "new_summary": ""}
    if new_summary:
        inbox.check_fields(new_summary, "", "", [])
        current = _summary(header)
        if current is None:
            raise ProposalRefused(t("change.no_summary"))
        if current != new_summary:
            change["old_summary"], change["new_summary"] = current, new_summary
    if old == new and not change["new_summary"]:
        raise ProposalRefused(t("change.nothing"))
    title = PurePosixPath(target).stem
    origin = "assistant de cet ordinateur via Radastra" if local else "claude.ai via le connecteur Radastra"
    parents = PurePosixPath(change["path"]).parts[:-1]
    properties = {
        "format": 1, "title": title, "type": "idea", "domain": parents[0] if parents else "",
        "status": "proposed", "summary": reason, "tags": [], "author": "claude",
        "source": f"{origin} ({now:%Y-%m-%d})", "proposed_at": now.isoformat(timespec="seconds"), "change": change,
    }
    dumped = yaml.safe_dump(properties, allow_unicode=True, sort_keys=False, width=1_000_000)
    data = f"---\n{dumped}---\n# {title}\n\n{reason}\n".encode("utf-8")
    if len(data) > MAX_FILE_BYTES:
        raise ProposalRefused(t("inbox.body_too_long", maximum=MAX_BODY))
    if read_change(frontmatter.loads(data.decode("utf-8")).metadata) != change:
        raise ProposalRefused(t("change.odd_characters"))  # YAML ne garde pas U+0085 tel quel
    # 50 caractères au plus : avec la date et le suffixe, le nom reste permis sur tous les systèmes (W5).
    return inbox.deposit_checked(config, f"{now:%Y-%m-%d %H%M%S} {title[:50].rstrip(' .')}", data)


def read_change(meta: dict) -> dict | None:
    """Modification décrite par l'en-tête d'une proposition ; None si c'est une note nouvelle.

    ValueError si elle est mal formée : le fichier a pu être modifié à la main.
    """
    if "change" not in meta:
        return None
    change = meta["change"]
    if not isinstance(change, dict) or not all(isinstance(change.get(key, ""), str) for key in FIELDS):
        raise ValueError("change")
    return {key: change.get(key, "") for key in FIELDS}


def _apply(change: dict, header: str, body: str) -> str | None:
    """Nouveau texte de la note ; None si la modification ne s'applique plus (Z6)."""
    if change["old"] and body.count(change["old"]) != 1:
        return None
    if change["new_summary"] and _summary(header) != change["old_summary"]:
        return None
    if not change["old"] and not change["new_summary"]:
        return None
    return body.replace(change["old"], change["new"], 1) if change["old"] else body


def _rows(change: dict, body: str) -> list[dict]:
    """Lignes montrées dans la fenêtre : retirées, ajoutées, et un peu de texte autour (Z5).

    Rien de ce qui change n'est jamais coupé : on ne valide que ce qu'on a vu.
    """
    if not change["old"]:
        return []
    start = body.index(change["old"])
    end = start + len(change["old"])
    first = body.rfind("\n", 0, start) + 1
    last = body.find("\n", end)
    last = len(body) if last < 0 else last
    before = body[first:last].split("\n")
    after = (body[first:start] + change["new"] + body[end:last]).split("\n")
    above, below = body[:first].split("\n")[:-1], body[last + 1:].split("\n") if last < len(body) else []
    while before and after and before[0] == after[0]:  # lignes communes : du contexte, pas un changement
        above.append(before.pop(0))
        after.pop(0)
    while before and after and before[-1] == after[-1]:
        below.insert(0, before.pop())
        after.pop()
    rows = [("same", line) for line in above[-CONTEXT:]] + [("old", line) for line in before]
    rows += [("new", line) for line in after] + [("same", line) for line in below[:CONTEXT]]
    return [{"kind": kind, "text": line} for kind, line in rows]


def describe(config: Config, change: dict, known: set[str] | None = None) -> dict:
    """Ce que la fenêtre montre : la note visée, l'état et les lignes (Z5, Z6). Lecture seule.

    `version` : empreinte de la note lue ; « Appliquer » la renvoie (Z7).
    """
    result = {"path": change["path"], "status": "stale", "rows": [], "version": "",
              "old_summary": change["old_summary"], "new_summary": change["new_summary"]}
    file = reader.galaxy_file(config, change["path"], known)
    if file is None:
        return {**result, "status": "missing"}
    try:
        data, header, body = _load(file)
    except (OSError, ValueError):
        return {**result, "status": "missing"}
    result["version"] = reader.version_of(data)
    if _apply(change, header, body) is None:
        # L'ancien et le nouveau passages restent lisibles, sans contexte.
        rows = [("old", line) for line in change["old"].split("\n")] if change["old"] else []
        rows += [("new", line) for line in change["new"].split("\n")] if change["new"] else []
        return {**result, "rows": [{"kind": kind, "text": line} for kind, line in rows]}
    return {**result, "status": "ready", "rows": _rows(change, body)}


def added_text(view: dict) -> str:
    """Lignes ajoutées, entières : un secret complété au milieu d'une ligne se voit (Z8)."""
    return "\n".join(row["text"] for row in view["rows"] if row["kind"] == "new")


def apply_change(config: Config, change: dict, source: Path, today: date, seen: object) -> str | None:
    """Écrit la note, puis retire la proposition (Z7). Renvoie None, ou la raison du refus.

    `seen` : empreinte de la note montrée à la personne.
    """
    file = reader.galaxy_file(config, change["path"])
    if file is None:
        return "note_missing"
    try:
        data, header, body = _load(file)
    except (OSError, ValueError):
        return "note_missing"
    new = _apply(change, header, body)
    if new is None:
        return "stale"
    if reader.version_of(data) != seen:
        return "note_changed"
    saved = reader.save_note(config, change["path"], new, reader.version_of(data), today=today,
                             summary=change["new_summary"] or None)
    if not saved["saved"]:
        return "note_changed" if saved["reason"] == "changed" else "failed"
    try:
        source.unlink()
    except OSError:  # la proposition reste : la note reprend son texte, pour ne pas l'appliquer deux fois
        try:
            file.write_bytes(data)
        except OSError:
            pass
        return "failed"
    return None
