"""Diagnostic de l'installation : `radastra --diagnostic` (section 20).

Vérifie la configuration, le coffre, l'accès à distance, le serveur HTTP et le
journal de mesure, puis dit en clair quoi faire. Ne modifie rien. Aucune
requête ne sort du PC sans l'option `--online` (I9).
"""

import http.client
import os
import ssl
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from radastra import vault
from radastra.config import Config, ConfigError, find_config_path, load_config, standard_config_path
from radastra.i18n import t

LOCAL_TIMEOUT = 2.0
ONLINE_TIMEOUT = 5.0
GITATTRIBUTES_LINE = "* text=auto eol=lf"

# (hôte, port, https, délai) -> code HTTP, ou None si personne ne répond.
Probe = Callable[[str, int, bool, float], int | None]


@dataclass(frozen=True)
class Check:
    """Un contrôle : « ok », « warn » ou « error », et sa phrase déjà traduite."""

    status: str
    text: str


def http_status(host: str, port: int, https: bool, timeout: float) -> int | None:
    """Code renvoyé par `GET /mcp`, sans suivre de redirection (I7, I9)."""
    if https:
        connection = http.client.HTTPSConnection(host, port, timeout=timeout, context=ssl.create_default_context())
    else:
        connection = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        connection.request("GET", "/mcp")
        return connection.getresponse().status
    except (OSError, http.client.HTTPException):  # refus, délai dépassé, certificat…
        return None
    finally:
        connection.close()


def config_source(path: Path) -> str:
    """Pourquoi ce fichier a été choisi (I3, section 13)."""
    if os.environ.get("RADASTRA_CONFIG"):
        return t("diag.source.env")
    if path == standard_config_path():
        return t("diag.source.standard")
    return t("diag.source.msix")


def check_vault(config: Config) -> list[Check]:
    """Notes servies en local, dépôt Git, fins de ligne (I4)."""
    notes = sum(1 for _ in vault.iter_notes(replace(config, visible_domains=None)))
    checks = [Check("ok", t("diag.vault", path=config.vault_path, notes=notes))]
    if not (config.vault_path / ".git").is_dir():
        checks.append(Check("warn", t("diag.no_git")))
    attributes = config.vault_path / ".gitattributes"
    try:
        lines = attributes.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        lines = []
    if GITATTRIBUTES_LINE not in (line.strip() for line in lines):
        checks.append(Check("warn", t("diag.no_gitattributes", line=GITATTRIBUTES_LINE)))
    return checks


def check_remote(config: Config) -> list[Check]:
    """Domaines visibles à distance et réglages Cloudflare Access (I5, I6)."""
    checks = []
    if not config.remote_domains:
        checks.append(Check("warn", t("diag.remote_empty")))
    else:
        folders = {p.name.casefold() for p in config.vault_path.iterdir() if p.is_dir()}
        missing = sorted(d for d in config.remote_domains if d.casefold() not in folders)
        if missing:
            checks.append(Check("error", t("diag.remote_missing", domains=", ".join(missing))))
        else:
            checks.append(Check("ok", t("diag.remote", domains=", ".join(sorted(config.remote_domains)))))
    if config.team_domain and config.audience:
        checks.append(Check("ok", t("diag.access", team=config.team_domain)))
    else:
        checks.append(Check("warn", t("diag.access_missing")))
    return checks


def check_server(config: Config, probe: Probe) -> Check:
    """Le serveur local doit répondre, et refuser sans jeton (I7)."""
    address = f"{config.host}:{config.port}"
    host = config.host.strip("[]")
    status = probe(host, config.port, False, LOCAL_TIMEOUT)
    if status is None:
        return Check("warn", t("diag.server_down", address=address))
    if status == 403:
        return Check("ok", t("diag.server_ok", address=address))
    if 200 <= status < 300:
        return Check("error", t("diag.server_open", address=address, code=status))
    return Check("warn", t("diag.server_other", address=address, code=status))


def check_usage(config: Config) -> Check:
    """Journal de mesure : présent, modifiable, ou à venir (I8). Ne le crée jamais."""
    path = config.usage_path
    if path is None:
        return Check("ok", t("diag.usage_off"))
    if not path.exists():
        return Check("ok", t("diag.usage_absent", path=path))
    if not path.is_file() or not os.access(path, os.W_OK):
        return Check("warn", t("diag.usage_readonly", path=path))
    return Check("ok", t("diag.usage", path=path, size=path.stat().st_size))


def check_online(config: Config, probe: Probe) -> Check:
    """L'adresse publique doit être protégée par Cloudflare Access (I9)."""
    if not config.public_host:
        return Check("warn", t("diag.online_no_host"))
    status = probe(config.public_host, 443, True, ONLINE_TIMEOUT)
    if status is None:
        return Check("warn", t("diag.online_down", host=config.public_host))
    if status in (401, 403):
        return Check("ok", t("diag.online_ok", host=config.public_host, code=status))
    if 200 <= status < 300:
        return Check("error", t("diag.online_open", host=config.public_host, code=status))
    return Check("warn", t("diag.online_other", host=config.public_host, code=status))


def diagnose(online: bool = False, probe: Probe = http_status) -> list[Check]:
    """Tous les contrôles, dans l'ordre ; s'arrête à la configuration si elle manque (I2)."""
    try:
        path = find_config_path()
        config = load_config(path)
    except ConfigError as error:
        return [Check("error", str(error))]
    checks = [Check("ok", t("diag.config", path=path, source=config_source(path)))]
    checks += check_vault(config)
    checks += check_remote(config)
    checks.append(check_server(config, probe))
    checks.append(check_usage(config))
    if online:
        checks.append(check_online(config, probe))
    return checks


def report(checks: list[Check]) -> tuple[str, int]:
    """Texte affiché et code de sortie : 1 s'il y a une erreur (I1)."""
    from radastra import version

    lines = [t("diag.title"), t("diag.version", version=version()), ""]  # I13
    lines += [t(f"diag.status.{check.status}", text=check.text) for check in checks]
    errors = sum(1 for c in checks if c.status == "error")
    warnings = sum(1 for c in checks if c.status == "warn")
    lines.append("")
    if errors or warnings:
        lines.append(t("diag.summary", errors=errors, warnings=warnings))
    else:
        lines.append(t("diag.all_ok"))
    return "\n".join(lines) + "\n", 1 if errors else 0
