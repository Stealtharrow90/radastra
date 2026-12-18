"""Lecture de la configuration de Radastra (fichier config.toml)."""

import os
import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

from radastra.i18n import t

# Dossiers jamais servis, même si la configuration les oublie.
ALWAYS_EXCLUDED = frozenset({".git", ".obsidian"})

# Mode HTTP : adresses acceptées et valeurs par défaut (spécification, S3 à S5).
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

# Mode HTTP : plafond de requêtes par minute (spécification, section 16).
DEFAULT_RATE_LIMIT = 60
MAX_RATE_LIMIT = 10_000
# Contrôle du coffre : âge d'une note périmée, en jours (section 19, H7 et H16).
DEFAULT_STALE_DAYS = 90
MAX_STALE_DAYS = 3650

# Cloudflare Access (spécification, A2) : l'espace est toujours un sous-domaine
# de cloudflareaccess.com ; l'adresse publique est un nom d'hôte simple.
TEAM_DOMAIN = re.compile(r"[a-z0-9][a-z0-9-]*\.cloudflareaccess\.com")
HOSTNAME = re.compile(r"(?=.{1,253}$)([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}")


class ConfigError(Exception):
    """Configuration absente ou invalide ; le message est déjà traduit."""


class ConfigMissing(ConfigError):
    """Aucun fichier de configuration : la fenêtre ouvre alors le coffre d'exemple (K9)."""


@dataclass(frozen=True)
class Config:
    vault_path: Path
    system_folder: str = "_systeme"
    inbox_folder: str = "_a_valider"
    # Dossier des modèles d'Obsidian, découpé en dossiers successifs ; vide = aucun (M5).
    templates_folder: tuple[str, ...] = ("_systeme", "modeles")
    excluded: frozenset[str] = ALWAYS_EXCLUDED
    language: str = "auto"
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    # Domaines listés dans [remote] : ce qui sera servi en mode HTTP.
    remote_domains: frozenset[str] = frozenset()
    # Filtre actif : None = tous les domaines (stdio) ; sinon seuls ceux-là.
    # Rempli au lancement par main(), jamais lu dans le fichier.
    visible_domains: frozenset[str] | None = None
    # Cloudflare Access : vides tant que l'accès à distance n'est pas réglé.
    team_domain: str = ""
    audience: str = ""
    public_host: str = ""
    # Requêtes acceptées par minute en mode HTTP (Q1 à Q5).
    rate_limit: int = DEFAULT_RATE_LIMIT
    # Journal de mesure des tokens servis (section 18) ; None = mesure coupée.
    usage_path: Path | None = None
    # Lectures récentes pour la fenêtre (E37) ; None = coupées, rien n'est écrit.
    reads_path: Path | None = None
    # Contrôle du coffre (section 19) : seuil de péremption, domaines déclarés
    # dans [[domains]] (None = aucun déclaré, H13), groupes [[isolation]] (H14).
    stale_days: int = DEFAULT_STALE_DAYS
    known_domains: frozenset[str] | None = None
    isolation: tuple[frozenset[str], ...] = ()
    # Fenêtre galaxie (E15) : dossier où son navigateur garde les réglages de
    # la page (espacement, vue…). None = fenêtre privée, rien n'est gardé.
    ui_storage: Path | None = None


def access_settings(remote: dict) -> tuple[str, str, str]:
    """Lit team_domain, audience et public_host dans [remote] (cas A2).

    Chaque réglage est facultatif ici ; c'est require_access() qui exige les
    deux premiers au lancement du mode HTTP. Lève ConfigError si l'un est mal formé.
    """
    checks = {"team_domain": TEAM_DOMAIN, "audience": None, "public_host": HOSTNAME}
    values = []
    for name, pattern in checks.items():
        value = remote.get(name, "")
        valid = isinstance(value, str) and (
            value == "" or (pattern.fullmatch(value) if pattern else value.strip() == value)
        )
        if not valid:
            raise ConfigError(t("config.invalid_setting", setting=f"remote.{name}"))
        values.append(value)
    return values[0], values[1], values[2]


def rate_limit_setting(remote: dict) -> int:
    """Lit [remote] rate_limit ; lève ConfigError si invalide (Q5).

    `True` est refusé à part : en Python, c'est aussi l'entier 1.
    """
    value = remote.get("rate_limit", DEFAULT_RATE_LIMIT)
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_RATE_LIMIT:
        raise ConfigError(t("config.invalid_rate_limit", maximum=MAX_RATE_LIMIT))
    return value


def measure_setting(data: dict) -> bool:
    """Lit [measure] enabled, vrai par défaut ; lève ConfigError si ce n'est pas un booléen (U5)."""
    value = data.get("measure", {}).get("enabled", True)
    if not isinstance(value, bool):
        raise ConfigError(t("config.invalid_measure"))
    return value


def recent_reads_setting(data: dict) -> bool:
    """Lit [measure] recent_reads, vrai par défaut ; lève ConfigError si ce n'est pas un booléen (E37)."""
    value = data.get("measure", {}).get("recent_reads", True)
    if not isinstance(value, bool):
        raise ConfigError(t("config.invalid_recent_reads"))
    return value


def stale_days_setting(data: dict) -> int:
    """Lit [lint] stale_days ; lève ConfigError si ce n'est pas un entier de 1 à 3650 (H16)."""
    value = data.get("lint", {}).get("stale_days", DEFAULT_STALE_DAYS)
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_STALE_DAYS:
        raise ConfigError(t("config.invalid_stale_days", maximum=MAX_STALE_DAYS))
    return value


def domains_setting(data: dict) -> frozenset[str] | None:
    """Identifiants des blocs [[domains]] ; None si aucun n'est déclaré (H13, H16)."""
    blocks = data.get("domains")
    if blocks is None:
        return None
    if not isinstance(blocks, list) or not all(
        isinstance(block, dict) and isinstance(block.get("id"), str) and block["id"].strip()
        for block in blocks
    ):
        raise ConfigError(t("config.invalid_setting", setting="domains.id"))
    return frozenset(block["id"] for block in blocks)


def isolation_setting(data: dict) -> tuple[frozenset[str], ...]:
    """Groupes [[isolation]] : au moins deux domaines différents chacun (H14, H16)."""
    blocks = data.get("isolation", [])
    groups = []
    if not isinstance(blocks, list):
        raise ConfigError(t("config.invalid_isolation"))
    for block in blocks:
        names = block.get("domains") if isinstance(block, dict) else None
        if not isinstance(names, list) or not all(isinstance(n, str) and n for n in names):
            raise ConfigError(t("config.invalid_isolation"))
        group = frozenset(name.casefold() for name in names)
        if len(group) < 2:
            raise ConfigError(t("config.invalid_isolation"))
        groups.append(group)
    return tuple(groups)


def require_access(config: Config) -> None:
    """Refuse le mode HTTP sans vérification du jeton Cloudflare Access (cas A1)."""
    if not config.team_domain or not config.audience:
        raise ConfigError(t("config.access_required"))


def remote_settings(remote: dict, forbidden: set[str]) -> frozenset[str]:
    """Lit la section [remote] et renvoie les domaines visibles à distance.

    `forbidden` : dossiers jamais servis à distance (système, boîte à valider,
    exclus). Lève ConfigError si la liste est mal formée ou en contient un (V8, V9).
    """
    domains = remote.get("domains", [])
    if not isinstance(domains, list) or not all(isinstance(d, str) and d for d in domains):
        raise ConfigError(t("config.invalid_remote_domains"))
    blocked = {name.casefold() for name in forbidden}
    for domain in domains:
        if domain.casefold() in blocked:
            raise ConfigError(t("config.forbidden_remote_domain", domain=domain))
    return frozenset(domains)


def server_settings(server: dict) -> tuple[str, int]:
    """Lit la section [server] et renvoie (host, port) ; lève ConfigError si invalide.

    `server` est le contenu de la section, déjà lu depuis le TOML ({} si absente).
    Messages : t("config.invalid_port", port=...) et t("config.invalid_host", host=...).
    """
    host = server.get("host", DEFAULT_HOST)
    port = server.get("port", DEFAULT_PORT)
    # S5 : adresse locale uniquement (un nombre ou une chaîne vide n'y figurent pas).
    if host not in LOCAL_HOSTS:
        raise ConfigError(t("config.invalid_host", host=host))
    # S4 : entier entre 1024 et 65535 ; bool exclu, car True est un int en Python.
    if not isinstance(port, int) or isinstance(port, bool) or not 1024 <= port <= 65535:
        raise ConfigError(t("config.invalid_port", port=port))
    return host, port


def inbox_setting(vault: dict) -> str:
    """Lit [vault] inbox_folder : un seul nom de dossier, à la racine du coffre (W15).

    Un chemin sur plusieurs niveaux échapperait au blocage de is_allowed(), qui
    compare dossier par dossier : la boîte serait alors servie.
    """
    value = vault.get("inbox_folder", "_a_valider")
    if (
        not isinstance(value, str)
        or value in ("", ".", "..")
        or any(c in value for c in "/\\:")
        or value != value.strip()
    ):
        raise ConfigError(t("config.invalid_inbox_folder"))
    return value


def templates_settings(vault: dict) -> tuple[str, ...]:
    """Lit et vérifie [vault] templates_folder (section 15, M4 et M5).

    Chemin relatif au coffre, barres obliques dans un sens ou dans l'autre. Refusé : absolu, lecteur
    Windows, « . » ou « .. », dossier vide (« a//b »).
    """
    value = vault.get("templates_folder", "_systeme/modeles")
    if not isinstance(value, str):
        raise ConfigError(t("config.invalid_templates_folder"))
    if value == "":
        return ()
    parts = tuple(value.replace("\\", "/").split("/"))
    if any(part in ("", ".", "..") or ":" in part for part in parts):
        raise ConfigError(t("config.invalid_templates_folder"))
    return parts


def standard_config_path() -> Path:
    """Emplacement standard du fichier de configuration, selon le système (C2)."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "Radastra" / "config.toml"


# Chemin de la copie MSIX, à partir du dossier des paquets (section 13).
MSIX_CONFIG = Path("Claude_*") / "LocalCache" / "Roaming" / "Radastra" / "config.toml"


def msix_packages_dir() -> Path:
    """Dossier des paquets MSIX de l'utilisateur (Windows)."""
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    return local / "Packages"


def msix_config_paths() -> list[Path]:
    """Copies de la configuration écrites par l'application Claude de bureau (C3, C7).

    Sous Windows, l'application Claude est un paquet MSIX : ce qu'elle écrit
    dans %APPDATA% atterrit dans le dossier privé du paquet. Le suffixe du nom
    de paquet n'est pas écrit en dur : il dépend de l'éditeur.
    """
    if sys.platform != "win32":
        return []
    packages = msix_packages_dir()
    return sorted(path for path in packages.glob(str(MSIX_CONFIG)) if path.is_file())


def expected_config_path() -> Path:
    """Où la configuration devrait être : RADASTRA_CONFIG si elle est définie, sinon l'emplacement standard.

    Son dossier est le « dossier de Radastra » : la copie du coffre d'exemple y est rangée (K9).
    """
    override = os.environ.get("RADASTRA_CONFIG")
    return Path(override) if override else standard_config_path()


def find_config_path() -> Path:
    """Trouve le fichier de configuration ; lève ConfigError sinon (section 13).

    Ordre : RADASTRA_CONFIG seule si elle est définie (C1), puis l'emplacement
    standard (C2, C4), puis une copie MSIX unique (C3). Jamais de choix au
    hasard entre plusieurs copies (C5).
    """
    override = os.environ.get("RADASTRA_CONFIG")
    if override:
        path = Path(override)
        if not path.is_file():
            raise ConfigMissing(t("config.not_found", paths=path))
        return path
    standard = standard_config_path()
    if standard.is_file():
        return standard
    copies = msix_config_paths()
    if len(copies) == 1:
        return copies[0]
    if copies:
        raise ConfigError(t("config.ambiguous", paths=", ".join(map(str, copies))))
    tried = [standard]
    if sys.platform == "win32":
        tried.append(msix_packages_dir() / MSIX_CONFIG)
    raise ConfigMissing(t("config.not_found", paths=", ".join(map(str, tried))))


def load_config(path: Path | None = None) -> Config:
    """Lit et vérifie la configuration ; lève ConfigError si elle est inutilisable."""
    path = path or find_config_path()
    if not path.is_file():
        raise ConfigError(t("config.not_found", paths=path))
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(t("config.invalid", path=path, error=error)) from error

    vault = data.get("vault", {})
    if "path" not in vault:
        raise ConfigError(t("config.missing_key", setting="vault.path"))
    vault_path = Path(vault["path"]).expanduser()
    if not vault_path.is_dir():
        raise ConfigError(t("vault.not_found", path=vault_path))
    host, port = server_settings(data.get("server", {}))
    system_folder = vault.get("system_folder", "_systeme")
    inbox_folder = inbox_setting(vault)
    templates_folder = templates_settings(vault)
    excluded = ALWAYS_EXCLUDED | set(vault.get("excluded", []))
    remote = data.get("remote", {})
    remote_domains = remote_settings(remote, {system_folder, inbox_folder} | excluded)
    team_domain, audience, public_host = access_settings(remote)
    rate_limit = rate_limit_setting(remote)
    # U2 : à côté du fichier de configuration, partagé par stdio et HTTP.
    usage_path = path.parent / "usage.jsonl" if measure_setting(data) else None
    # E37 : au même endroit, pour que la fenêtre lise ce que les deux serveurs ont écrit.
    reads_path = path.parent / "lectures-recentes.json" if recent_reads_setting(data) else None

    return Config(
        vault_path=vault_path.resolve(),
        system_folder=system_folder,
        inbox_folder=inbox_folder,
        templates_folder=templates_folder,
        excluded=excluded,
        language=data.get("language", "auto"),
        host=host,
        port=port,
        remote_domains=remote_domains,
        team_domain=team_domain,
        audience=audience,
        public_host=public_host,
        rate_limit=rate_limit,
        usage_path=usage_path,
        reads_path=reads_path,
        stale_days=stale_days_setting(data),
        known_domains=domains_setting(data),
        isolation=isolation_setting(data),
        ui_storage=path.parent / "fenetre",
    )
