"""Brancher Radastra à Claude depuis la fenêtre (section 30).

Claude de bureau lit la liste de ses serveurs MCP dans `claude_desktop_config.json`.
Sa place a changé plusieurs fois sous Windows, et le bouton « Modifier la
configuration » de l'application peut ouvrir une copie qu'elle ne lit pas. La fenêtre
trouve donc le bon fichier et y ajoute une seule entrée, au clic de la personne : le
reste du fichier est gardé, et une copie de sécurité est faite avant.

Pour Claude Code et les autres assistants, Radastra n'écrit rien : la fenêtre donne la
commande à copier.
"""

import json
import os
import shlex
import shutil
import sys
from datetime import datetime
from pathlib import Path

from radastra.config import standard_config_path

SERVER = "radastra"
FILE_NAME = "claude_desktop_config.json"
BACKUP_SUFFIX = ".avant-radastra"
MAX_BYTES = 5_000_000  # au-delà, ce n'est pas un fichier de réglages


def config_candidates() -> list[Path]:
    """Places possibles du fichier, de la plus récente à la plus ancienne (B2)."""
    if sys.platform == "win32":
        local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        roaming = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        folders = sorted((local / "Claude-Data").glob("[Cc]laude_*"))
        folders += [p / "LocalCache" / "Roaming" / "Claude" for p in sorted((local / "Packages").glob("Claude_*"))]
        folders.append(roaming / "Claude")
    elif sys.platform == "darwin":
        folders = [Path.home() / "Library" / "Application Support" / "Claude"]
    else:
        folders = [Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "Claude"]
    return [folder / FILE_NAME for folder in folders]


def desktop_config_path() -> Path | None:
    """Le fichier que Claude de bureau lit ; None si l'application n'a jamais été ouverte ici (B2)."""
    candidates = config_candidates()
    # « Claude-Data » n'existe qu'avec les versions récentes, qui ne lisent plus les anciennes places.
    recent = [path for path in candidates if path.parent.parent.name == "Claude-Data"]
    for group in (recent, [path for path in candidates if path not in recent]):
        files = [path for path in group if path.is_file()]
        if files:  # plusieurs installations : celle qui a servi en dernier
            return max(files, key=lambda path: path.stat().st_mtime) if group is recent else files[0]
        folders = [path for path in group if path.parent.is_dir()]
        if folders:
            return max(folders, key=lambda path: path.parent.stat().st_mtime) if group is recent else folders[0]
    return None


def server_command() -> str | None:
    """Chemin complet du programme que Claude doit lancer ; None s'il n'est pas durable (B3).

    Avec `uvx`, le programme vit dans un cache que uv peut effacer : le brancher
    marcherait aujourd'hui et casserait plus tard.
    """
    name = "radastra.exe" if sys.platform == "win32" else "radastra"
    program = Path(sys.executable).parent / name  # à côté de radastra-ui.exe, ou de python avec uv
    if not program.is_file() or "archive-v0" in program.parts:
        return None
    return str(program)


def server_entry(command: str, config_file: Path | None) -> dict:
    """Entrée à écrire ; l'emplacement de la configuration n'est donné que s'il est inhabituel (B4)."""
    entry: dict = {"command": command}
    if config_file is not None and config_file != standard_config_path():
        entry["env"] = {"RADASTRA_CONFIG": str(config_file)}
    return entry


def _read(path: Path) -> dict:
    """Contenu du fichier ; {} s'il manque ou s'il est vide. ValueError s'il n'est pas utilisable."""
    try:
        if path.stat().st_size > MAX_BYTES:
            raise ValueError("size")
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}
    if not text.strip():
        return {}
    data = json.loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
        raise ValueError("shape")
    return data


def _works(entry) -> bool:
    """L'entrée lance-t-elle un programme qui existe ? Un nom sans chemin est laissé tel quel (B5)."""
    command = entry.get("command") if isinstance(entry, dict) else None
    if not isinstance(command, str) or not command:
        return False
    env = entry.get("env")
    chosen = env.get("RADASTRA_CONFIG") if isinstance(env, dict) else None
    if isinstance(chosen, str) and Path(chosen).is_absolute() and not Path(chosen).is_file():
        return False  # configuration déplacée : le serveur ne démarrerait pas
    return not Path(command).is_absolute() or Path(command).is_file()


def code_command(entry: dict) -> str:
    """Commande à coller dans un terminal pour Claude Code (B7)."""
    parts = ["claude", "mcp", "add", "--scope", "user"]
    for key, value in entry.get("env", {}).items():
        parts += ["--env", f"{key}={value}"]
    parts += ["--transport", "stdio", SERVER, "--", entry["command"]]  # une option entre --env et le nom
    if sys.platform != "win32":
        return shlex.join(parts)
    # PowerShell : guillemets simples ; un guillemet simple s'y double.
    return " ".join(p if p == "--" or not set(p) & set(" '&()$;,`") else "'" + p.replace("'", "''") + "'" for p in parts)


def status(config_file: Path | None) -> dict:
    """État du branchement, en lecture seule (B1)."""
    command = server_command()
    if command is None:
        return {"desktop": "temporary", "path": "", "command": "", "code": ""}
    entry = server_entry(command, config_file)
    result = {"command": command, "code": code_command(entry), "path": ""}
    path = desktop_config_path()
    if path is None:
        return {**result, "desktop": "missing"}
    result["path"] = str(path)
    try:
        servers = _read(path).get("mcpServers", {})
    except (OSError, ValueError, RecursionError):
        return {**result, "desktop": "unreadable"}
    if SERVER not in servers:
        return {**result, "desktop": "off"}
    return {**result, "desktop": "on" if _works(servers[SERVER]) else "broken"}


def _write_private(target: Path, data: bytes, like: Path) -> None:
    """Écrit un fichier avec les droits de `like` : il peut contenir les clés d'autres serveurs."""
    target.unlink(missing_ok=True)  # reste d'un essai interrompu
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with open(descriptor, "wb") as file:
        file.write(data)
    if like.exists():
        shutil.copymode(like, target)


def connect_desktop(config_file: Path | None) -> dict:
    """Ajoute Radastra aux serveurs de Claude de bureau (B4 à B6) ; ne touche à rien d'autre."""
    before = status(config_file)
    if before["desktop"] not in ("off", "broken"):
        return {"ok": before["desktop"] == "on", **before}
    path = Path(before["path"]).resolve()  # à travers un lien : le lien reste un lien
    temporary = path.with_name(path.name + ".radastra-tmp")
    try:
        data = _read(path)
        servers = data.setdefault("mcpServers", {})
        entry = server_entry(before["command"], config_file)
        old = servers.get(SERVER)
        if isinstance(old, dict):  # réparation : les autres réglages de l'entrée sont gardés
            kept = {key: value for key, value in old.items() if key not in ("command", "args", "env")}
            env = old.get("env") if isinstance(old.get("env"), dict) else {}
            env = {key: value for key, value in env.items() if key != "RADASTRA_CONFIG"} | entry.get("env", {})
            entry = {**kept, "command": entry["command"], **({"env": env} if env else {})}
        servers[SERVER] = entry
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        if path.exists():
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            backup = path.with_name(f"{path.name}{BACKUP_SUFFIX}-{stamp}")
            _write_private(backup, path.read_bytes(), like=path)
        _write_private(temporary, text.encode("utf-8"), like=path)
        temporary.replace(path)
    except (OSError, ValueError, RecursionError):
        try:
            temporary.unlink(missing_ok=True)  # il contient peut-être des clés : rien ne traîne
        except OSError:
            pass
        return {"ok": False, **status(config_file), "failed": True}
    after = status(config_file)
    return {"ok": after["desktop"] == "on", **after}
