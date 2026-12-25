"""Boîte à valider : dépôt des propositions de note faites par l'assistant (section 17).

Seule écriture de Radastra sur le disque. Tout est décidé ici, jamais par
l'assistant : l'emplacement du fichier, son nom, son en-tête. Chaque refus
lève ProposalRefused avec un message déjà traduit ; un refus ne laisse jamais
de fichier derrière lui, même si l'écriture échoue en cours de route (W6).

Le texte reçu doit être traité comme écrit par un attaquant : une page web lue
par l'assistant peut lui avoir dicté la proposition.
"""

import hashlib
import re
import threading
import unicodedata
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

import frontmatter
import yaml

from radastra.config import Config
from radastra.i18n import t
from radastra.sensitive import find_sensitive

MAX_TITLE = 120  # en unités UTF-16, comme les noms de fichiers NTFS (W5)
# Et en octets UTF-8 : Linux et macOS limitent un nom de fichier à 255 octets, horodatage,
# suffixe et « .md » compris (W5, trouvé par les tests sous Linux le 2026-12-20).
MAX_TITLE_BYTES = 200
MAX_SUMMARY = 300
MAX_BODY = 20_000
MAX_TAGS = 10
MAX_NAME = 64  # longueur d'un tag ou du domaine (W7)
MAX_PENDING = 50
MAX_FILE_BYTES = 100_000  # garde globale sur le fichier écrit (W8)
MAX_SUFFIX = 100

# Caractères refusés dans un titre (N4) : syntaxe des liens d'Obsidian et
# caractères interdits dans un nom de fichier sous Windows.
FORBIDDEN_TITLE_CHARS = frozenset('[]#^|:?*"<>\\/')

# Catégories Unicode invisibles ou trompeuses (W5) : contrôle (dont U+0085,
# que YAML 1.1 lit comme un saut de ligne), format (inversion d'écriture,
# espace de largeur nulle, BOM), demi-paires UTF-16, usage privé, non attribué,
# séparateurs de ligne et de paragraphe. Les espaces insécables (Zs) restent permis.
HIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"})

# Noms que Windows réserve à des périphériques, avec ou sans extension.
WINDOWS_RESERVED = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{i}" for i in range(1, 10)}
    | {f"lpt{i}" for i in range(1, 10)}
)

DOMAIN = re.compile(r"[a-z0-9][a-z0-9-]*")
TAG = re.compile(r"[^\s#,\[\]{}]+")

# Le comptage des propositions et la création du fichier se font d'un bloc :
# deux appels simultanés ne peuvent pas dépasser le plafond (W8).
_WRITE_LOCK = threading.Lock()


class ProposalRefused(Exception):
    """Proposition refusée ; le message est déjà traduit et ne dit rien de la boîte."""


def has_hidden(text: str) -> bool:
    """Vrai si le texte contient un caractère invisible ou trompeur (W5, W6, W7)."""
    return any(unicodedata.category(c) in HIDDEN_CATEGORIES for c in text)


def has_surrogate(text: str) -> bool:
    """Demi-paire UTF-16 isolée : impossible à écrire en UTF-8 (W6)."""
    return any(unicodedata.category(c) == "Cs" for c in text)


def utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def clean_title(title: str) -> str:
    """Titre vérifié (W5) ; `’` devient `'` comme dans Obsidian (N3, N4)."""
    if not isinstance(title, str) or has_hidden(title):
        raise ProposalRefused(t("inbox.invalid_title", maximum=MAX_TITLE))
    title = title.replace("’", "'")
    if (
        not title.strip()
        or utf16_length(title) > MAX_TITLE
        or len(title.encode("utf-8")) > MAX_TITLE_BYTES
        or title != title.strip()
        or title.endswith(".")
        or any(c in FORBIDDEN_TITLE_CHARS for c in title)
        or title.split(".")[0].casefold() in WINDOWS_RESERVED
    ):
        raise ProposalRefused(t("inbox.invalid_title", maximum=MAX_TITLE))
    return title


def check_fields(summary: str, body: str, domain: str, tags: Sequence[str]) -> None:
    """Résumé, texte, domaine et tags (W6, W7)."""
    if (
        not isinstance(summary, str)
        or not summary.strip()
        or len(summary) > MAX_SUMMARY
        or has_hidden(summary)
    ):
        raise ProposalRefused(t("inbox.invalid_summary", maximum=MAX_SUMMARY))
    if not isinstance(body, str) or len(body) > MAX_BODY or has_surrogate(body):
        raise ProposalRefused(t("inbox.body_too_long", maximum=MAX_BODY))
    if not isinstance(domain, str) or len(domain) > MAX_NAME or (domain and not DOMAIN.fullmatch(domain)):
        raise ProposalRefused(t("inbox.invalid_domain"))
    if (
        isinstance(tags, str)
        or len(tags) > MAX_TAGS
        or not all(
            isinstance(tag, str) and len(tag) <= MAX_NAME and TAG.fullmatch(tag) and not has_hidden(tag)
            for tag in tags
        )
    ):
        raise ProposalRefused(t("inbox.invalid_tags", maximum=MAX_TAGS))


def inbox_dir(config: Config) -> Path:
    """Dossier de la boîte : exactement `<coffre>/<inbox_folder>`, créé s'il manque (W11).

    Refusé si le réglage n'est pas un simple nom de dossier, ou si la boîte est un
    lien ou une jonction : après résolution, elle doit rester à sa place, pas
    seulement dans le coffre (sinon une jonction vers un domaine ferait servir
    la proposition sans validation).
    """
    name = config.inbox_folder
    if (
        not isinstance(name, str)
        or name in ("", ".", "..")
        or any(c in name for c in "/\\:")
        or name != name.strip()
    ):
        raise ProposalRefused(t("inbox.unavailable"))
    target = config.vault_path / name
    try:
        target.mkdir(exist_ok=True)
        resolved = target.resolve(strict=True)
    except OSError as error:  # lien cassé, fichier à la place du dossier…
        raise ProposalRefused(t("inbox.unavailable")) from error
    if (
        not resolved.is_dir()
        or resolved.parent != config.vault_path
        or resolved.name.casefold() != name.casefold()
    ):
        raise ProposalRefused(t("inbox.unavailable"))
    return resolved


TOP_HEADING = re.compile(r"#[ \t]+(.*?)[ \t]*#*[ \t]*")


def drop_repeated_title(title: str, text: str) -> str:
    """Retire un premier titre « # … » identique au titre de la proposition (W17).

    Radastra écrit déjà « # <titre> » sous l'en-tête : sans cela, le titre apparaît deux fois.
    Comparaison sans tenir compte des majuscules ni de l'apostrophe typographique ;
    un autre titre, ou un « ## … », reste tel quel.
    """
    first, _, rest = text.partition("\n")
    found = TOP_HEADING.fullmatch(first.strip().replace("’", "'"))
    if found is None or found.group(1).casefold() != title.casefold():
        return text
    return rest.lstrip("\n")


def render(title: str, summary: str, body: str, domain: str, tags: Sequence[str], now: datetime,
           source: str | None = None) -> str:
    """Texte complet du fichier : en-tête produit par yaml, puis le texte reçu (W9, W10).

    `source` : d'où vient la proposition ; par défaut le connecteur (W9), sinon le collage (C8).
    """
    header = {
        "format": 1,
        "title": title,
        "type": "idea",
        "domain": domain,
        "status": "proposed",
        "summary": summary,
        "tags": list(tags),
        "author": "claude",
        "source": source or f"claude.ai via le connecteur Radastra ({now:%Y-%m-%d})",
        "proposed_at": now.isoformat(timespec="seconds"),
    }
    dumped = yaml.safe_dump(header, allow_unicode=True, sort_keys=False, width=1_000_000)
    text = body.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    text = drop_repeated_title(title, text)
    return f"---\n{dumped}---\n# {title}\n\n{text}\n" if text else f"---\n{dumped}---\n# {title}\n"


def _create(path: Path, data: bytes) -> bool:
    """Crée le fichier sans jamais écraser (W4) ; False si le nom est pris.

    Si l'écriture échoue après la création, le fichier est retiré : un refus
    ne laisse rien dans la boîte (W6).
    """
    try:
        file = open(path, "xb")  # « x » : le système refuse si le fichier existe
    except FileExistsError:
        return False
    except OSError as error:  # nom ou chemin trop long, accès refusé…
        raise ProposalRefused(t("inbox.unavailable")) from error
    try:
        with file:
            file.write(data)
    except OSError as error:  # disque plein…
        path.unlink(missing_ok=True)
        raise ProposalRefused(t("inbox.unavailable")) from error
    return True


def write_proposal(
    config: Config,
    title: str,
    summary: str,
    body: str,
    domain: str = "",
    tags: Sequence[str] = (),
    now: datetime | None = None,
    local: bool = False,
) -> str:
    """Dépose une proposition ; renvoie le nom du fichier créé (W2 à W11, W14).

    `local` : reçue du serveur local, et non de claude.ai (W9).
    """
    now = now or datetime.now().astimezone()
    source = f"assistant de cet ordinateur via Radastra ({now:%Y-%m-%d})" if local else None
    stem, data = prepare(title, summary, body, domain, tags, now, source)
    return deposit_checked(config, stem, data)


def deposit_checked(config: Config, stem: str, data: bytes) -> str:
    """Dépose un fichier déjà vérifié, si la boîte n'est pas pleine (W8, W11)."""
    with _WRITE_LOCK:
        inbox = inbox_dir(config)
        if count_pending(inbox) >= MAX_PENDING:
            raise ProposalRefused(t("inbox.full", maximum=MAX_PENDING))
        return deposit(inbox, stem, data)


def prepare(title: str, summary: str, body: str, domain: str, tags: Sequence[str], now: datetime,
            source: str | None = None) -> tuple[str, bytes]:
    """Vérifie une proposition et la met en forme, sans rien écrire (W5 à W10) : (début du nom, contenu)."""
    title = clean_title(title)
    check_fields(summary, body, domain, tags)
    data = render(title, summary, body, domain, tags, now, source).encode("utf-8")
    if len(data) > MAX_FILE_BYTES:
        raise ProposalRefused(t("inbox.body_too_long", maximum=MAX_BODY))
    return f"{now:%Y-%m-%d %H%M%S} {title}", data


def count_pending(inbox: Path) -> int:
    """Propositions `.md` en attente dans la boîte (W8)."""
    return sum(1 for path in inbox.glob("*.md") if path.is_file())


def deposit(inbox: Path, stem: str, data: bytes) -> str:
    """Crée le fichier sous un nom libre (W4) ; à appeler sous _WRITE_LOCK, après le comptage."""
    for attempt in range(1, MAX_SUFFIX + 1):
        name = f"{stem}.md" if attempt == 1 else f"{stem} ({attempt}).md"
        if _create(inbox / name, data):
            return name
    raise ProposalRefused(t("inbox.full", maximum=MAX_PENDING))


MAX_SHOWN = 100  # propositions montrées dans la fenêtre (E36) ; la boîte en garde 50 en temps normal


def _text(value, limit: int) -> str:
    """Valeur d'en-tête en texte court : un en-tête modifié à la main peut contenir n'importe quoi."""
    if value is None:
        return ""
    return str(value)[:limit]


def pending_proposals(config: Config) -> dict:
    """Propositions en attente, pour l'écran « À valider » de la fenêtre (E36).

    Lecture seule : la boîte n'est jamais créée ici. Seuls les fichiers `.md`
    posés directement dans la boîte sont lus, jamais un lien ; un fichier trop
    gros est listé sans son texte. Les plus récentes d'abord (le nom commence
    par la date). Le texte est renvoyé tel quel : c'est la page qui l'affiche
    comme du texte, jamais comme du HTML (E7).
    """
    from radastra.changes import added_text, describe, read_change  # import tardif : changes.py importe ce module

    from radastra.ui.reader import galaxy_paths

    known: set[str] | None = None
    folder = config.inbox_folder
    result = {"folder": folder, "items": [], "unavailable": False, "more": 0}
    if not (config.vault_path / folder).exists():
        return result
    try:
        inbox = inbox_dir(config)
    except ProposalRefused:
        result["unavailable"] = True
        return result
    files = sorted(
        (path for path in inbox.glob("*.md") if path.is_file() and not path.is_symlink()),
        key=lambda path: path.name,
        reverse=True,
    )
    result["more"] = max(0, len(files) - MAX_SHOWN)
    for path in files[:MAX_SHOWN]:
        item = {"file": path.name, "title": path.stem, "domain": "", "summary": "", "proposed_at": "",
                "tags": [], "body": "", "too_big": False, "version": "", "sensitive": []}
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                item["too_big"] = True
            else:
                data = path.read_bytes()
                item["version"] = hashlib.sha256(data).hexdigest()  # « Garder » corrigé vérifie qu'elle n'a pas changé (V10)
                post = frontmatter.loads(data.decode("utf-8-sig"))
                meta = post.metadata if isinstance(post.metadata, dict) else {}
                item["title"] = _text(meta.get("title"), MAX_TITLE * 2) or path.stem
                item["domain"] = _text(meta.get("domain"), MAX_NAME)
                item["summary"] = _text(meta.get("summary"), MAX_SUMMARY)
                item["proposed_at"] = _text(meta.get("proposed_at"), 40)
                tags = meta.get("tags")
                item["tags"] = [_text(tag, MAX_NAME) for tag in tags[:MAX_TAGS]] if isinstance(tags, list) else []
                item["body"] = post.content
                change = read_change(meta)
                if change is not None:  # modification d'une note existante (section 32)
                    known = galaxy_paths(config) if known is None else known  # une seule lecture du coffre
                    item["change"] = describe(config, change, known)
                    item["body"] = added_text(item["change"])  # l'alerte secrets porte sur ces lignes
                item["sensitive"] = find_sensitive({**item, "summary": f"{item['summary']}\n{change['new_summary']}"}
                                                   if change else item)  # V11 : prévient, ne bloque pas
        except Exception:  # fichier illisible ou en-tête cassé : listé par son nom, sans texte
            item["body"] = ""
        result["items"].append(item)
    return result
