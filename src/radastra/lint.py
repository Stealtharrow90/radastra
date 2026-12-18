"""Contrôle du coffre : `radastra --lint` (section 19).

Relit toutes les notes et signale ce qui abîme la mémoire : liens cassés ou
ambigus, notes orphelines, périmées ou remplacées, en-têtes faux, domaines mal
rangés, doublons. Lecture seule : rien n'est jamais écrit ni corrigé ici.
"""

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from radastra import vault
from radastra.config import Config
from radastra.i18n import t
from radastra.notes import Note, all_files, as_date, isolated, near, normalize, parse_note, resolve

# Types de relation autorisés (format 1, spécification section 2).
RELATIONS = frozenset(
    {"depends_on", "based_on", "supplies", "filmed_for", "used_by", "part_of", "superseded_by"}
)
# Décision 7 : ces notes ne se périment jamais (H7).
NEVER_STALE = frozenset({"decision", "preference"})
REQUIRED = ("format", "title", "type", "summary", "updated")  # H10

# Ordre d'affichage des sortes de problèmes dans le rapport.
KINDS = (
    "unreadable", "header", "missing", "broken", "ambiguous", "orphan", "stale",
    "expired", "superseded", "domain", "relation", "folder", "isolation", "duplicate",
)


@dataclass(frozen=True)
class Problem:
    """Un problème trouvé : sa sorte, la note (ou le dossier), un détail déjà traduit."""

    kind: str
    path: str
    detail: str = ""


@dataclass(frozen=True)
class LintResult:
    problems: list[Problem]
    notes: int
    domains_checked: bool


def parse(config: Config, path: Path, problems: list[Problem]) -> Note | None:
    """Lit une note ; un fichier illisible ou un en-tête faux devient un problème (H9)."""
    note = parse_note(config, path)
    if note.error == "unreadable":
        problems.append(Problem("unreadable", note.path))
        return None
    if note.error == "no_header":
        problems.append(Problem("header", note.path, t("lint.detail.no_header")))
    elif note.error == "bad_header":
        problems.append(Problem("header", note.path, t("lint.detail.bad_header")))
    return note


def is_empty(value: object) -> bool:
    return value is None or (isinstance(value, (str, list, dict)) and not str(value).strip("[]{} "))


def check_links(notes: list[Note], files: list[str], config: Config) -> list[Problem]:
    """Liens cassés, ambigus, entre domaines cloisonnés ; orphelines (H4 à H6, H14)."""
    problems: list[Problem] = []
    incoming: set[str] = set()
    system = normalize(config.system_folder)
    for note in notes:
        for target, _ in note.links:
            found = resolve(target, files)
            if not found:
                problems.append(Problem("broken", note.path, broken_detail(target, files)))
            elif len(found) > 1:
                problems.append(Problem("ambiguous", note.path, t("lint.detail.ambiguous", target=target, count=len(found))))
            else:
                incoming |= {found[0]} - {note.path}
                # Le dossier système n'est jamais un domaine cloisonné : ses notes
                # (réveil, index) peuvent viser tous les domaines (D5).
                if isolated(note.folder, found[0], config):
                    problems.append(Problem("isolation", note.path, t("lint.detail.isolation", target=found[0])))
    for note in notes:
        if note.path not in incoming and normalize(note.parts[0]) != system:
            problems.append(Problem("orphan", note.path))
    return problems


def broken_detail(target: str, files: list[str]) -> str:
    """Détail d'un lien cassé, avec la note proche si seuls l'apostrophe ou les
    accents diffèrent (H5) : Obsidian ne la trouverait pas, mais c'est sans doute elle."""
    if len(found := resolve(target, files, form=near)) == 1:
        return t("lint.detail.broken_near", target=target, near=found[0])
    return t("lint.detail.broken", target=target)


def stale_age(kind: str, updated: date | None, system: bool, today: date, config: Config) -> int | None:
    """Âge en jours si la note est périmée, sinon None (H7) ; partagé avec la galaxie (E5).

    Jamais périmées : notes sans date, notes système, décisions et préférences.
    """
    if updated is None or system or kind.casefold() in NEVER_STALE:
        return None
    age = (today - updated).days
    return age if age > config.stale_days else None


def check_headers(note: Note, today: date, config: Config) -> list[Problem]:
    """Propriétés obligatoires, péremption, domaine, relations (H7, H8, H10 à H12)."""
    if not note.header_ok:
        return []
    meta, problems = note.meta, []
    # Notes du dossier système (réveil, index, journal) : jamais périmées, et
    # `updated` facultatif ; le journal, par exemple, ne fait que s'allonger.
    system = normalize(note.parts[0]) == normalize(config.system_folder)
    required = [key for key in REQUIRED if not (system and key == "updated")]
    missing = [key for key in required if is_empty(meta.get(key))]
    if missing:
        problems.append(Problem("missing", note.path, ", ".join(missing)))
    updated = as_date(meta.get("updated"))
    if meta.get("updated") is not None and updated is None:
        problems.append(Problem("missing", note.path, t("lint.detail.bad_date", name="updated")))
    age = stale_age(str(meta.get("type") or ""), updated, system, today, config)
    if age is not None:
        problems.append(Problem("stale", note.path, t("lint.detail.days", days=age)))
    until = as_date(meta.get("valid_until"))
    if until and until < today:
        problems.append(Problem("expired", note.path, until.isoformat()))
    if not is_empty(meta.get("superseded_by")):
        problems.append(Problem("superseded", note.path, str(meta["superseded_by"])))
    domain = meta.get("domain")
    if (
        note.folder
        and normalize(note.folder) != normalize(config.system_folder)
        and not is_empty(domain)
        and normalize(str(domain)) != normalize(note.folder)
    ):
        problems.append(Problem("domain", note.path, t("lint.detail.domain", domain=domain, folder=note.folder)))
    for key in sorted({key for _, key in note.links if key and key not in RELATIONS}):
        problems.append(Problem("relation", note.path, key))
    return problems


def check_folders(notes: list[Note], config: Config) -> list[Problem]:
    """Dossiers de notes absents des [[domains]] déclarés (H13)."""
    if config.known_domains is None:
        return []
    known = {normalize(name) for name in config.known_domains}
    skipped = {normalize(n) for n in config.excluded | {config.system_folder, config.inbox_folder}}
    folders = sorted({note.folder for note in notes if note.folder})
    return [
        Problem("folder", f"{folder}/")
        for folder in folders
        if not folder.startswith(".") and normalize(folder) not in skipped | known
    ]


def check_duplicates(notes: list[Note]) -> list[Problem]:
    """Même nom de fichier ou même titre, sans casse ni accents (H15)."""
    groups: list[tuple[str, ...]] = []
    for key in (lambda n: Path(n.path).stem, lambda n: str(n.meta.get("title") or Path(n.path).stem)):
        by_key: dict[str, list[str]] = defaultdict(list)
        for note in notes:
            by_key[vault._fold(key(note))].append(note.path)
        groups += [tuple(paths) for paths in by_key.values() if len(paths) > 1]
    unique = list(dict.fromkeys(groups))  # un groupe trouvé deux fois n'est montré qu'une fois
    return [Problem("duplicate", " = ".join(paths)) for paths in unique]


def check(config: Config, today: date | None = None) -> LintResult:
    """Contrôle tout le coffre, en mode local (tous les domaines, H2)."""
    config = replace(config, visible_domains=None)
    today = today or date.today()
    problems: list[Problem] = []
    notes = [note for path in vault.iter_notes(config) if (note := parse(config, path, problems))]
    problems += check_links(notes, all_files(config), config)
    for note in notes:
        problems += check_headers(note, today, config)
    problems += check_folders(notes, config)
    problems += check_duplicates(notes)
    order = {kind: index for index, kind in enumerate(KINDS)}
    problems = list(dict.fromkeys(problems))  # même lien cassé trois fois : montré une fois
    problems.sort(key=lambda p: (order[p.kind], p.path, p.detail))
    checked = len(notes) + sum(1 for p in problems if p.kind == "unreadable")
    return LintResult(problems, checked, config.known_domains is not None)


def report(config: Config, today: date | None = None) -> str:
    """Texte affiché par `radastra --lint` (H1)."""
    result = check(config, today)
    lines = [t("lint.title", notes=result.notes, days=config.stale_days), ""]
    if not result.problems:
        lines.append(t("lint.none"))
    by_kind: dict[str, list[Problem]] = defaultdict(list)
    for problem in result.problems:
        by_kind[problem.kind].append(problem)
    for kind in KINDS:
        if kind not in by_kind:
            continue
        lines.append(t(f"lint.kind.{kind}", count=len(by_kind[kind])))
        for problem in by_kind[kind]:
            lines.append(t("lint.line_detail" if problem.detail else "lint.line", path=problem.path, detail=problem.detail))
        lines.append("")
    if not result.domains_checked:
        lines.append(t("lint.no_domains"))
    if result.problems:
        lines.append(t("lint.total", count=len(result.problems)))
    return "\n".join(lines).rstrip() + "\n"
