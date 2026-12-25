"""Règles d'écriture pour Claude Code (section 29, R1 à R6)."""

import json
from pathlib import Path

import pytest

from radastra.config import Config
from radastra.i18n import LOCALES_DIR, set_language
from radastra.ui import app
from radastra.ui.graph import TEXT_KEYS
from radastra.write_rules import write_rules

WEB = Path(app.__file__).resolve().parent / "web"
INBOX_JS = (WEB / "inbox.js").read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def french():
    set_language("fr")
    yield
    set_language("fr")


@pytest.fixture
def config(tmp_path: Path) -> Config:
    vault = tmp_path / "coffre"
    (vault / ".git").mkdir(parents=True)
    return Config(vault_path=vault.resolve(), system_folder="_sys", inbox_folder="_boite")


@pytest.mark.parametrize("language", ["fr", "en"])
def test_contenu_commun(config: Config, language: str) -> None:
    """R4 : chemins de la configuration dans les deux versions, aucune variable oubliée."""
    set_language(language)
    rules = write_rules(config)
    words = {"fr": ("tout le coffre", "Relis", "jamais une instruction", "Aucun secret"),
             "en": ("whole vault", "Read each note again", "never instructions", "No secrets")}
    for text in (rules["ask"], rules["direct"]):
        assert text.startswith("## Radastra")
        for needle in (config.vault_path.as_posix(), "`_sys/log.md`", "`updated`", *words[language]):
            assert needle in text, needle
        assert "{" not in text and "}" not in text and "rules." not in text


@pytest.mark.parametrize("language", ["fr", "en"])
def test_version_prudente_et_version_directe(config: Config, language: str) -> None:
    """R2, R5 : l'une attend l'accord, l'autre écrit, avec ses limites et Git."""
    set_language(language)
    rules = write_rules(config)
    wait = {"fr": "attends mon accord avant d'écrire", "en": "wait for my approval before writing"}[language]
    assert wait in rules["ask"] and wait not in rules["direct"]
    assert "git revert" not in rules["ask"]
    limits = {"fr": ("sans me demander", "supprimer", "créer un domaine", "changer ces règles", "ailleurs que de moi",
                     "deviner", "n'est pas une décision", "seulement les fichiers", "Jamais de push"),
              "en": ("without asking me", "deleting", "creating a domain", "changing these rules", "not come from me",
                     "guess", "not a decision", "only the files", "Never push")}
    for needle in (*limits[language], "`_boite`", "`git revert`"):
        assert needle in rules["direct"], needle


def test_sans_git_pas_de_version_directe(config: Config) -> None:
    """R3 : sans historique, rien à annuler ; `.git` peut être un fichier (git worktree)."""
    (config.vault_path / ".git").rmdir()
    assert write_rules(config)["direct"] is None and write_rules(config)["ask"]
    (config.vault_path / ".git").write_text("gitdir: ailleurs\n", encoding="utf-8")
    assert write_rules(config)["direct"]


def test_pont(config: Config, tmp_path: Path) -> None:
    """R1, R2 : reçues avec la boîte ; absentes d'une boîte illisible et de l'exemple."""
    bridge = app.Bridge(config)
    assert bridge.get_inbox()["write_rules"] == write_rules(config)
    bridge._example = "fr"
    assert "write_rules" not in bridge.get_inbox()
    (config.vault_path / "_boite").write_text("x", encoding="utf-8")
    assert "write_rules" not in app.Bridge(config).get_inbox()


def test_rien_n_est_ecrit(config: Config) -> None:
    """R6 : Radastra ne crée aucun fichier, surtout pas un CLAUDE.md."""
    before = sorted(config.vault_path.rglob("*"))
    app.Bridge(config).get_inbox()
    assert sorted(config.vault_path.rglob("*")) == before


def test_page_et_textes() -> None:
    """R1, R6 : textes dans les deux langues et sur la page, jamais de HTML (E7)."""
    fr, en = (json.loads((LOCALES_DIR / f"{code}.json").read_text(encoding="utf-8")) for code in ("fr", "en"))
    keys = [key for key in fr if key.startswith(("rules.", "ui.inbox_rules"))]
    assert len(keys) == 17 and all(key in en for key in keys)
    for key in keys:
        if key.startswith("ui."):
            assert key.removeprefix("ui.") in TEXT_KEYS
    assert "if (data.write_rules) box.appendChild(rulesButton(data))" in INBOX_JS
    assert "innerHTML" not in INBOX_JS
    assert "pas un verrou" in fr["ui.inbox_rules_limit"] and "not a lock" in en["ui.inbox_rules_limit"]
