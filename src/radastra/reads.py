"""Lectures récentes : les notes que Claude vient de lire (section 22, E37).

Le serveur MCP et la fenêtre galaxie sont deux programmes séparés, et la
fenêtre n'ouvre aucun port : le serveur laisse donc un petit fichier que la
fenêtre relit, pour allumer les étoiles lues (E38).

Règle de vie privée (décision 29) : seules les lectures des 2 dernières heures
sont gardées ; chaque écriture efface les plus anciennes. Une lecture, c'est
l'heure, le chemin de la note, le mode et les tokens servis. Jamais le texte
d'une note, jamais un texte cherché. `[measure] recent_reads = false` coupe tout.
"""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

from radastra.config import Config

WINDOW = timedelta(hours=2)
MAX_ENTRIES = 500  # plafond : un fichier qui ne grossit jamais sans fin
MAX_PATH = 500
FUTURE_SLACK = timedelta(minutes=5)  # horloge un peu en avance : la lecture reste valable
FILE_VERSION = 1


def _parse_time(value: object) -> datetime | None:
    """Heure ISO avec fuseau ; None si illisible ou sans fuseau."""
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def _valid(entry: object, now: datetime) -> bool:
    """Lecture bien formée et datée des 2 dernières heures (E37)."""
    if not isinstance(entry, dict):
        return False
    moment = _parse_time(entry.get("time"))
    path, mode, tokens = entry.get("path"), entry.get("mode"), entry.get("tokens")
    return (
        moment is not None
        and now - WINDOW <= moment <= now + FUTURE_SLACK
        and isinstance(path, str)
        and 0 < len(path) <= MAX_PATH
        and mode in ("stdio", "http")
        and isinstance(tokens, int)
        and not isinstance(tokens, bool)
        and tokens >= 0
    )


def _load(path: Path, now: datetime) -> list[dict]:
    """Lectures valables du fichier, dans l'ordre d'écriture ; liste vide si illisible."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return []
    entries = data.get("reads") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return []
    return [
        {"time": e["time"], "path": e["path"], "mode": e["mode"], "tokens": e["tokens"]}
        for e in entries
        if _valid(e, now)
    ]


def record(config: Config, note_path: str, mode: str, tokens: int, now: datetime | None = None) -> None:
    """Ajoute une lecture et efface celles de plus de 2 heures ; ne fait jamais échouer l'outil."""
    if config.reads_path is None:
        return
    moment = now or datetime.now().astimezone()
    entries = _load(config.reads_path, moment)
    entries.append({"time": moment.isoformat(timespec="seconds"), "path": note_path, "mode": mode, "tokens": tokens})
    entries = [e for e in entries if _valid(e, moment)][-MAX_ENTRIES:]
    temporary = config.reads_path.with_name(config.reads_path.name + f".{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps({"version": FILE_VERSION, "reads": entries}, ensure_ascii=False),
                             encoding="utf-8", newline="\n")
        temporary.replace(config.reads_path)  # remplacement d'un bloc : jamais de fichier à moitié écrit
    except OSError:
        temporary.unlink(missing_ok=True)  # une lecture perdue vaut mieux qu'une réponse refusée


def recent(config: Config, now: datetime | None = None) -> dict:
    """Lectures des 2 dernières heures, les plus récentes d'abord, pour la fenêtre (E38)."""
    if config.reads_path is None:
        return {"enabled": False, "items": [], "window_minutes": int(WINDOW.total_seconds() // 60)}
    moment = now or datetime.now().astimezone()
    items = list(reversed(_load(config.reads_path, moment)))
    return {"enabled": True, "items": items, "window_minutes": int(WINDOW.total_seconds() // 60)}
