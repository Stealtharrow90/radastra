"""Mesure des tokens servis par Radastra (section 18).

Chaque réponse d'outil ajoute une ligne au journal local : heure, outil, mode,
taille. Jamais le contenu, ni chemin, ni texte cherché. La commande
`radastra --usage` résume ce journal à côté du coût d'une lecture complète du
coffre. Les tokens sont estimés : le compte exact du modèle n'existe pas hors ligne.
"""

import json
import math
from collections import defaultdict
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

from radastra import vault
from radastra.config import Config
from radastra.i18n import t

CHARS_PER_TOKEN = 4
DAYS_SHOWN = 7


def estimate_tokens(text: str) -> int:
    """Tokens estimés : 4 caractères par token, arrondi au supérieur."""
    return math.ceil(len(text) / CHARS_PER_TOKEN)


def record(config: Config, tool: str, mode: str, text: str, now: datetime | None = None) -> None:
    """Ajoute une ligne au journal (U1) ; ne fait jamais échouer l'outil (U3, U4)."""
    if config.usage_path is None:
        return
    entry = {
        "time": (now or datetime.now().astimezone()).isoformat(timespec="seconds"),
        "tool": tool,
        "mode": mode,
        "chars": len(text),
        "tokens": estimate_tokens(text),
    }
    try:
        with open(config.usage_path, "a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(entry) + "\n")
    except OSError:
        pass  # U4 : une mesure perdue vaut mieux qu'une réponse refusée


def read_entries(path: Path) -> tuple[list[dict], int]:
    """Lignes valides du journal, et nombre de lignes ignorées (U7)."""
    entries: list[dict] = []
    ignored = 0
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return [], 0
    for line in lines:
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
            day = date.fromisoformat(str(entry["time"])[:10])
            valid = (
                isinstance(entry["tool"], str)
                and entry["mode"] in ("stdio", "http")
                and isinstance(entry["tokens"], int)
                and not isinstance(entry["tokens"], bool)
                and entry["tokens"] >= 0
            )
        except (ValueError, KeyError, TypeError):
            valid = False
        if valid:
            entries.append({**entry, "day": day})
        else:
            ignored += 1
    return entries, ignored


def vault_tokens(config: Config) -> int:
    """Coût estimé de toutes les notes que ce mode peut servir, lues d'un coup."""
    total = 0
    for note in vault.list_notes(config):
        try:
            total += estimate_tokens(vault.read_note(config, note.path))
        except vault.NoteNotFound:
            continue
    return total


def report(config: Config, today: date | None = None) -> str:
    """Texte affiché par `radastra --usage` (U6, U8)."""
    today = today or date.today()
    local = vault_tokens(config)
    remote = vault_tokens(replace(config, visible_domains=config.remote_domains))
    lines = [t("usage.title", chars=CHARS_PER_TOKEN), ""]

    entries, ignored = read_entries(config.usage_path) if config.usage_path else ([], 0)
    if not entries:
        lines.append(t("usage.no_data"))
    else:
        lines.append(t("usage.by_tool"))
        tools: dict[str, list[int]] = defaultdict(list)
        for entry in entries:
            tools[f"{entry['tool']} ({entry['mode']})"].append(entry["tokens"])
        for name in sorted(tools):
            values = tools[name]
            lines.append(
                t("usage.tool_line", tool=name, calls=len(values), tokens=sum(values),
                  average=round(sum(values) / len(values)))
            )
        lines += ["", t("usage.by_day", days=DAYS_SHOWN)]
        for offset in range(DAYS_SHOWN - 1, -1, -1):
            day = today - timedelta(days=offset)
            values = [e["tokens"] for e in entries if e["day"] == day]
            lines.append(t("usage.day_line", day=day.isoformat(), calls=len(values), tokens=sum(values)))
    lines += ["", t("usage.vault", local=local, remote=remote)]
    if ignored:
        lines.append(t("usage.ignored", count=ignored))
    return "\n".join(lines)
