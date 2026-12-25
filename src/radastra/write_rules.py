"""Règles d'écriture pour Claude Code (section 29, décision 35).

Claude Code peut modifier les fichiers du coffre sans passer par Radastra. La
fenêtre prépare seulement un texte de règles, que la personne colle dans son
`CLAUDE.md` personnel. C'est une consigne, pas un verrou : Radastra n'écrit
jamais ce fichier et ne peut pas vérifier que Claude la suit.
"""

from radastra.config import Config
from radastra.i18n import t
from radastra.validate import LOG_FILE


def has_git(config: Config) -> bool:
    """Coffre suivi par Git : sans historique, « annule » ne marcherait pas (R3).

    `.git` est un dossier, ou un fichier dans une copie de travail (`git worktree`).
    """
    return (config.vault_path / ".git").exists()


def write_rules(config: Config) -> dict[str, str | None]:
    """Les deux versions des règles ; `direct` vaut None sans Git (R2, R3)."""
    values = {
        "vault": config.vault_path.as_posix(),
        "log": f"{config.system_folder}/{LOG_FILE}",
        "inbox": config.inbox_folder,
    }

    def text(mode: str) -> str:
        return "\n".join(t(f"rules.{part}", **values) for part in ("intro", mode, "common"))

    return {"ask": text("ask"), "direct": text("direct") if has_git(config) else None}
