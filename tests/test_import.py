"""Importer ce que Claude sait de moi (section 27, I1 à I6)."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from radastra import bootstrap, paste
from radastra.config import Config
from radastra.i18n import LOCALES_DIR, set_language
from radastra.ui import app
from radastra.ui.graph import TEXT_KEYS

WEB = Path(app.__file__).resolve().parent / "web"
INBOX_JS = (WEB / "inbox.js").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 15, 9, 30, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def french():
    set_language("fr")
    yield
    set_language("fr")


@pytest.fixture
def config(tmp_path: Path) -> Config:
    """Petit coffre français : domaines « jardin » et « cuisine », dossier système, boîte, dossier au nom invalide."""
    vault = tmp_path / "coffre"
    (vault / "_systeme").mkdir(parents=True)
    (vault / "_systeme" / "log.md").write_text("# Journal\n", encoding="utf-8")
    for name in ("jardin", "cuisine", "Notes Perso", "_a_valider"):
        (vault / name).mkdir()
    return Config(vault_path=vault.resolve())


def example_block(prompt: str) -> str:
    """Le bloc d'exemple du message, de « === RADASTRA NOTE === » à « === END === »."""
    match = re.search(r"^=== RADASTRA NOTE ===$.*?^=== END ===$", prompt, re.S | re.M)
    assert match, "le message doit montrer un bloc complet"
    return match.group(0)


# --- I2 : le message ---------------------------------------------------------------------------------


@pytest.mark.parametrize("language", ["fr", "en"])
def test_message_complet(config: Config, language: str) -> None:
    """I2 : domaines d'abord, 10 notes au plus, un seul bloc de code, limites de memory_write, aucun secret."""
    set_language(language)
    prompt = bootstrap.import_prompt(config)
    for needle in (paste.START, paste.END, "\n---\n", "title:", "domain:", "summary:", "tags:",
                   "10", "120", "300", "[ ] # ^ | : ? * \" < > \\ /", "```", "==="):
        assert needle in prompt, needle
    words = {"fr": ("domaines", "un seul bloc de code", "Aucun secret", "N'invente rien", "mot de passe",
                    "« Source : conversation du AAAA-MM-JJ »", "première personne", "« À vérifier »"),
             "en": ("domains", "a single code block", "No secrets", "Don't make anything up", "password",
                    '"Source: conversation of YYYY-MM-DD"', "first person", '"To check"')}
    for needle in words[language]:
        assert needle in prompt, needle
    assert "{" not in prompt and "}" not in prompt  # aucune variable oubliée


def test_message_en_anglais_par_repli(config: Config) -> None:
    """I2 : langue sans traduction, repli sur l'anglais."""
    set_language("de")
    assert bootstrap.import_prompt(config).startswith("I want to seed Radastra")


def test_memes_cles_en_deux_langues() -> None:
    """I2 : les textes de l'import existent en français et en anglais."""
    fr = json.loads((LOCALES_DIR / "fr.json").read_text(encoding="utf-8"))
    en = json.loads((LOCALES_DIR / "en.json").read_text(encoding="utf-8"))
    keys = [k for k in fr if k.startswith("import.") or k.startswith("ui.inbox_import")]
    assert len(keys) == 13 and all(k in en for k in keys)


# --- I3 : domaines du coffre ---------------------------------------------------------------------


def test_domaines_cites_tries(config: Config) -> None:
    """I3 : domaines valides, triés, sans dossier système, boîte ni nom invalide."""
    prompt = bootstrap.import_prompt(config)
    assert "à réutiliser s'ils conviennent : cuisine, jardin. Dis-moi" in prompt
    assert "Notes Perso" not in prompt and "_a_valider" not in prompt and "_systeme" not in prompt


def test_sans_domaine_phrase_absente(tmp_path: Path) -> None:
    """I3 : coffre sans domaine, la phrase disparaît sans laisser de trou."""
    vault = tmp_path / "vide"
    vault.mkdir()
    prompt = bootstrap.import_prompt(Config(vault_path=vault.resolve()))
    assert "réutiliser" not in prompt
    assert "pourrais écrire. Dis-moi aussi" in prompt


# --- I4 : l'exemple du message passe le collage ------------------------------------------------------


@pytest.mark.parametrize("language", ["fr", "en"])
def test_exemple_accepte_par_le_collage(config: Config, language: str) -> None:
    """I4 : l'exemple, collé tel quel, donne exactement une proposition valide."""
    set_language(language)
    prompt = bootstrap.import_prompt(config)
    result = paste.paste_proposals(config, "```text\n" + example_block(prompt) + "\n```", now=NOW)
    assert result["status"] == "done" and result["added"] == 1 and result["refused"] == []
    # I2 : l'exemple montre la ligne d'origine, qui arrive dans le texte de la proposition.
    source = {"fr": "Source : mémoire", "en": "Source: memory"}[language]
    inbox = config.vault_path / config.inbox_folder
    assert source in next(inbox.glob("*.md")).read_text(encoding="utf-8")


@pytest.mark.parametrize("language", ["fr", "en"])
def test_message_entier_ne_cree_qu_une_proposition(config: Config, language: str) -> None:
    """I4 : coller le message lui-même ne crée que la note d'exemple (aucun autre faux bloc)."""
    set_language(language)
    result = paste.paste_proposals(config, bootstrap.import_prompt(config), now=NOW)
    assert result["added"] == 1 and result["refused"] == []


# --- I1, I2 : pont et page -----------------------------------------------------------------------------


def test_pont_donne_le_message(config: Config) -> None:
    """I2 : le message arrive avec la liste de la boîte, sans fonction de plus."""
    data = app.Bridge(config).get_inbox()
    assert data["import_prompt"] == bootstrap.import_prompt(config)


def test_boite_illisible_sans_message(config: Config) -> None:
    """I1 : boîte illisible (fichier à la place du dossier), pas de bouton donc pas de message."""
    (config.vault_path / "_a_valider").rmdir()
    (config.vault_path / "_a_valider").write_text("x", encoding="utf-8")
    data = app.Bridge(config).get_inbox()
    assert data["unavailable"] and "import_prompt" not in data


def test_page_bouton_et_demo() -> None:
    """I1 : bouton seulement avec une vraie boîte et un message ; jamais de HTML (E7)."""
    assert "if (data.domains && data.import_prompt) box.appendChild(importButton(data))" in INBOX_JS
    assert INBOX_JS.index("importButton(data))") < INBOX_JS.index("pasteButton(data))")
    assert "innerHTML" not in INBOX_JS


def test_page_copie_et_repli() -> None:
    """I5 : presse-papiers, sinon sélection et message Ctrl+C ; message en lecture seule."""
    assert "navigator.clipboard.writeText" in INBOX_JS and "area.select()" in INBOX_JS
    assert "texts.inbox_import_copy_failed" in INBOX_JS and "area.readOnly = true" in INBOX_JS


def test_page_mode_emploi() -> None:
    """I6 : trois étapes, avertissements (abonnement, quota), bouton vers le collage."""
    for key in ("inbox_import", "inbox_import_step1", "inbox_import_step2", "inbox_import_step3",
                "inbox_import_plans", "inbox_import_cost", "inbox_import_label", "inbox_import_copy",
                "inbox_import_copied", "inbox_import_copy_failed", "inbox_import_paste"):
        assert key in TEXT_KEYS and key in INBOX_JS
    assert 'paste.addEventListener("click", function () { showPaste(data); })' in INBOX_JS


@pytest.mark.parametrize("language", ["fr", "en"])
def test_avertissement_honnete(language: str) -> None:
    """I6 : gratuit = mémoire seule, payant = anciennes conversations, projets, quota ; jamais « tout »."""
    data = json.loads((LOCALES_DIR / f"{language}.json").read_text(encoding="utf-8"))
    plans, cost = data["ui.inbox_import_plans"], data["ui.inbox_import_cost"]
    words = {"fr": ("gratuit", "payant", "projet", "quota", "unique"),
             "en": ("free", "paid", "project", "quota", "one-time")}
    for word in words[language]:
        assert word in plans + cost, word
    assert "tout ce que" not in plans and "everything you" not in plans
