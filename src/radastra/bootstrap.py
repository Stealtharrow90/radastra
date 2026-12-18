"""Importer ce que Claude sait de moi (section 27, décision 33).

Radastra n'a pas d'intelligence artificielle : il prépare seulement un message
que la personne colle dans claude.ai. Claude y répond avec des notes au format
de la section 26, que la personne colle ensuite dans « À valider ». Rien n'est
envoyé, aucun réseau.
"""

from radastra.config import Config
from radastra.i18n import t
from radastra.validate import existing_domains


def import_prompt(config: Config) -> str:
    """Message tout prêt, dans la langue de la fenêtre, avec les domaines du coffre (I2, I3)."""
    domains = existing_domains(config)
    line = t("import.domains", domains=", ".join(domains)) if domains else ""
    return t("import.prompt", domains=line)
