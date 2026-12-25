"""Valider une proposition dans la fenêtre (section 25, décision 33) : la garder ou la refuser.

Garder : la proposition devient une note `<domaine>/<titre>.md` (statut
`active`), elle quitte la boîte et une ligne est ajoutée au journal du coffre.
Refuser : elle est rangée dans le sous-dossier des refus de la boîte, jamais
supprimée ; la boîte n'étant jamais servie, elle reste hors de la mémoire.

La page ne donne qu'un nom de fichier, choisi dans la liste de la boîte : il
est revérifié ici (un nom simple, un `.md` posé directement dans la boîte,
pas un lien). Le texte de la proposition vient d'Internet : il est recopié
tel quel, jamais interprété.
"""

import hashlib
import os
import threading
from datetime import date
from pathlib import Path

import frontmatter
import yaml

from radastra.config import Config
from radastra.i18n import t
from radastra.inbox import (
    DOMAIN,
    MAX_FILE_BYTES,
    MAX_NAME,
    MAX_SUFFIX,
    ProposalRefused,
    clean_title,
    has_surrogate,
    inbox_dir,
)
from radastra.sensitive import find_sensitive

# Sous-dossier des refus, dans la langue du coffre (comme ses dossiers système).
REFUSED_FOLDER = {"fr": "refusees", "en": "refused"}
LOG_FILE = "log.md"

_LOCK = threading.Lock()  # garder et refuser ne se croisent jamais sur un même fichier


def _language(config: Config) -> str:
    from radastra.choose_vault import vault_language

    return vault_language(config.vault_path) or "fr"


def refused_folder(config: Config) -> str:
    return REFUSED_FOLDER[_language(config)]


def proposal_file(config: Config, name: object) -> Path | None:
    """Fichier de la boîte désigné par la page, ou None s'il n'en est pas un (V1)."""
    if not isinstance(name, str) or not name.endswith(".md") or name != Path(name).name or name.startswith("."):
        return None
    if not (config.vault_path / config.inbox_folder).exists():
        return None
    try:
        inbox = inbox_dir(config)
    except ProposalRefused:
        return None
    path = inbox / name
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
        return None
    return path


def existing_domains(config: Config) -> list[str]:
    """Domaines du coffre : dossiers de premier niveau au nom de domaine valide (D4)."""
    blocked = {name.casefold() for name in config.excluded | {config.inbox_folder, config.system_folder}}
    try:
        folders = [p for p in config.vault_path.iterdir() if p.is_dir() and not p.is_symlink()]
    except OSError:
        return []
    return sorted(p.name for p in folders if DOMAIN.fullmatch(p.name) and p.name.casefold() not in blocked)


def title_taken(config: Config, title: str) -> bool:
    """Une note du même nom existe déjà quelque part : les liens [[titre]] deviendraient ambigus (V4)."""
    wanted = f"{title}.md".casefold()
    excluded = {name.casefold() for name in config.excluded | {config.inbox_folder}}
    for path in config.vault_path.rglob("*.md"):
        parts = path.relative_to(config.vault_path).parts
        if path.name.casefold() == wanted and not any(part.casefold() in excluded for part in parts[:-1]):
            return True
    return False


def _render(meta: dict, body: str, domain: str, today: date) -> bytes:
    """En-tête de la note gardée : celui de la proposition, statut `active`, domaine choisi, date du jour (V3)."""
    header = dict(meta)
    header["domain"] = domain
    header["status"] = "active"
    header["updated"] = today  # une date YAML, sans guillemets, comme dans les autres notes
    dumped = yaml.safe_dump(header, allow_unicode=True, sort_keys=False, width=1_000_000)
    text = body.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    return (f"---\n{dumped}---\n{text}\n" if text else f"---\n{dumped}---\n").encode("utf-8")


def _log(config: Config, title: str, domain: str, today: date, edited: bool = False,
         key: str | None = None) -> bool:
    """Ajoute une ligne au journal du coffre ; False si le journal manque ou refuse l'écriture (V5)."""
    log = config.vault_path / config.system_folder / LOG_FILE
    if log.is_symlink() or not log.is_file():
        return False
    key = key or ("validate.log_kept_edited" if edited else "validate.log_kept")
    line = t(key, date=today.isoformat(), title=title, domain=domain)
    try:
        data = log.read_bytes()
        prefix = b"" if not data or data.endswith(b"\n") else b"\n"
        with log.open("ab") as file:
            file.write(prefix + line.encode("utf-8") + b"\n")
    except OSError:
        return False
    return True


def _corrected(correction: object, data: bytes, title: str, body: str) -> tuple[str, str] | dict:
    """Titre et texte corrigés dans la fenêtre (V9, V10), ou le refus à renvoyer.

    La correction n'est acceptée que si la proposition n'a pas changé depuis son
    ouverture (empreinte SHA-256 donnée par la liste). Le titre passe les mêmes
    contrôles que pour `memory_write` (W5). Si le titre change et que le texte
    commence encore par « # <ancien titre> », cette ligne suit le nouveau titre.
    """
    if not isinstance(correction, dict):
        return {"status": "refused", "reason": "invalid"}
    new_title, new_body, version = (correction.get(key) for key in ("title", "body", "version"))
    if not isinstance(version, str) or version != hashlib.sha256(data).hexdigest():
        return {"status": "refused", "reason": "changed"}
    if not isinstance(new_body, str) or has_surrogate(new_body) or len(new_body) > MAX_FILE_BYTES:
        return {"status": "refused", "reason": "too_long"}
    try:
        new_title = clean_title(new_title)
    except ProposalRefused as error:
        return {"status": "refused", "reason": "title", "message": str(error)}
    text = new_body.replace("\r\n", "\n").replace("\r", "\n")
    first, newline, rest = text.lstrip("\n").partition("\n")
    if new_title != title and first.strip() == f"# {title}":
        text = f"# {new_title}{newline}{rest}"
    return new_title, text


def _link(config: Config, path: str) -> str:
    """Nom de la note pour le journal ; son chemin si une autre note porte le même nom."""
    stem = Path(path).stem
    same = [p for p in config.vault_path.rglob("*.md") if p.stem.casefold() == stem.casefold()]
    return stem if len(same) < 2 else f"{path.removesuffix('.md')}|{stem}"


def _keep_change(config: Config, name: object, seen: object, confirmed: object, today: date) -> dict | None:
    """Applique une modification proposée (Z7) ; None si la proposition est une note nouvelle.

    `seen` : {"version", "note"}, empreintes de la proposition et de la note montrées dans la fenêtre.
    """
    from radastra.changes import added_text, apply_change, describe, read_change

    with _LOCK:
        source = proposal_file(config, name)
        if source is None:
            return None  # keep_proposal donne la réponse habituelle
        try:
            raw = source.read_bytes()
            meta = frontmatter.loads(raw.decode("utf-8-sig")).metadata
        except Exception:  # en-tête cassé : même chose
            return None
        try:
            change = read_change(meta)
        except ValueError:
            return {"status": "refused", "reason": "invalid"}
        if change is None:
            return None
        if not isinstance(seen, dict) or seen.get("version") != hashlib.sha256(raw).hexdigest():
            return {"status": "refused", "reason": "changed"}
        if confirmed is not True:
            found = find_sensitive({"summary": change["new_summary"], "body": added_text(describe(config, change))})
            if found:
                return {"status": "sensitive", "found": found}
        reason = apply_change(config, change, source, today, seen.get("note"))
        if reason is not None:
            return {"status": "refused", "reason": reason}
        logged = _log(config, _link(config, change["path"]), "", today, key="validate.log_changed")
    return {"status": "kept", "path": change["path"], "log": logged, "changed": True}


def keep_proposal(config: Config, name: object, domain: object, new_domain: object = False,
                  today: date | None = None, correction: object = None, confirmed: object = False) -> dict:
    """Garde une proposition (V1 à V6), corrigée ou non (V9, V10), après l'alerte secrets (V11, V12).

    `correction` : None, ou {"title", "body", "version"} venus de la fenêtre.
    `confirmed` : True quand la personne a répondu « Garder quand même » à l'alerte.

    Renvoie {"status": "kept", "path", "log"}, {"status": "sensitive", "found"}
    (ce qui ressemble à un secret : la page doit le confirmer),
    {"status": "new_domain", "domain"} (domaine absent du coffre : la page doit
    le confirmer) ou {"status": "refused", "reason"} avec `reason` parmi
    `missing`, `invalid`, `domain`, `exists`, `changed`, `title` (avec
    `message`), `too_long` et `failed`. Un refus ne change rien au coffre.
    """
    today = today or date.today()
    change = _keep_change(config, name, correction, confirmed, today)
    if change is not None:
        return change
    if not isinstance(domain, str) or len(domain) > MAX_NAME or not DOMAIN.fullmatch(domain):
        return {"status": "refused", "reason": "domain"}
    blocked = {n.casefold() for n in config.excluded | {config.inbox_folder, config.system_folder}}
    if domain.casefold() in blocked:
        return {"status": "refused", "reason": "domain"}
    with _LOCK:
        source = proposal_file(config, name)
        if source is None:
            return {"status": "refused", "reason": "missing"}
        try:
            raw = source.read_bytes()
            post = frontmatter.loads(raw.decode("utf-8-sig"))
            meta = post.metadata
            if not isinstance(meta, dict):
                return {"status": "refused", "reason": "invalid"}
            title = clean_title(meta.get("title"))
        except ProposalRefused:
            return {"status": "refused", "reason": "invalid"}
        except Exception:  # en-tête cassé, fichier illisible
            return {"status": "refused", "reason": "invalid"}
        body = post.content
        if isinstance(correction, dict) and "title" not in correction:
            # Gardée telle quelle : c'est bien le texte montré, pas un fichier réécrit depuis.
            if correction.get("version") != hashlib.sha256(raw).hexdigest():
                return {"status": "refused", "reason": "changed"}
            correction = None
        if correction is not None:
            fixed = _corrected(correction, raw, title, body)
            if isinstance(fixed, dict):
                return fixed
            title, body = fixed
            meta = dict(meta)
            meta["title"] = title
        folder = config.vault_path / domain
        if folder.is_dir() and folder.is_symlink():
            return {"status": "refused", "reason": "domain"}
        if not folder.is_dir() and (folder.exists() or folder.is_symlink()):
            return {"status": "refused", "reason": "domain"}
        if title_taken(config, title):
            return {"status": "refused", "reason": "exists"}
        if confirmed is not True:
            found = find_sensitive({"title": title, "summary": meta.get("summary"), "tags": meta.get("tags"),
                                    "body": body})
            if found:
                return {"status": "sensitive", "found": found}
        if not folder.is_dir() and new_domain is not True:
            return {"status": "new_domain", "domain": domain}
        data = _render(meta, body, domain, today)
        if len(data) > MAX_FILE_BYTES:
            return {"status": "refused", "reason": "too_long"}
        target = folder / f"{title}.md"
        created_folder = not folder.exists()
        created = False
        try:
            folder.mkdir(exist_ok=True)
            with open(target, "xb") as file:  # « x » : jamais d'écrasement
                created = True
                file.write(data)
        except OSError:
            if created:  # écriture interrompue (disque plein) : pas de note à moitié écrite
                target.unlink(missing_ok=True)
            if created_folder:
                _remove_empty(folder)
            return {"status": "refused", "reason": "failed"}
        try:
            source.unlink()
        except OSError:  # la proposition reste : on retire la note pour ne pas avoir les deux
            target.unlink(missing_ok=True)
            if created_folder:
                _remove_empty(folder)
            return {"status": "refused", "reason": "failed"}
        logged = _log(config, title, domain, today, edited=correction is not None)
    return {"status": "kept", "path": f"{domain}/{title}.md", "log": logged}


def _remove_empty(folder: Path) -> None:
    try:
        folder.rmdir()  # seulement s'il est vide
    except OSError:
        pass


def refuse_proposal(config: Config, name: object) -> dict:
    """Range une proposition dans le dossier des refus de la boîte, sans rien supprimer (V7)."""
    with _LOCK:
        source = proposal_file(config, name)
        if source is None:
            return {"status": "refused", "reason": "missing"}
        folder = source.parent / refused_folder(config)
        try:
            if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
                return {"status": "refused", "reason": "failed"}
            folder.mkdir(exist_ok=True)
            stem = source.stem
            for attempt in range(1, MAX_SUFFIX + 1):
                target = folder / (source.name if attempt == 1 else f"{stem} ({attempt}).md")
                if not target.exists():
                    os.rename(source, target)  # sous Windows, refuse d'écraser
                    return {"status": "moved", "folder": f"{config.inbox_folder}/{folder.name}"}
        except OSError:
            return {"status": "refused", "reason": "failed"}
    return {"status": "refused", "reason": "failed"}
