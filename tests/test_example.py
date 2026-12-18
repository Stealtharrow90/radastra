"""Coffre d'exemple : notes de Camille et d'Alex, dates, lectures inventées, démo (section 23, K1 à K8)."""

import re
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from radastra import lint
from radastra.example import EXAMPLE_ROOT, example_reads, reference_date, shift_text
from radastra.ui.app import WEB_DIR
from radastra.ui.demo import FOLDERS, demo_data, demo_script, example_config

# Par langue : hubs (dossier → titre), notes périmées voulues, phrase du Réveil.
LANGUAGES = {
    "fr": {
        "hubs": {"cuisine": "Cuisine", "voyages": "Voyages", "musique": "Musique", "lectures": "Lectures",
                 "explorations": "Explorations"},
        "stale": ["lectures/Carnet de citations.md", "voyages/Islande.md"],
        "wake": ("reveil.md", "personne inventée"),
    },
    "en": {
        "hubs": {"cooking": "Cooking", "travel": "Travel", "music": "Music", "reading": "Reading",
                 "explorations": "Explorations"},
        "stale": ["reading/Quote notebook.md", "travel/Iceland.md"],
        "wake": ("wake-up.md", "made-up person"),
    },
}
BOTH = pytest.mark.parametrize("language", sorted(LANGUAGES))


def vault(language: str) -> Path:
    return EXAMPLE_ROOT / language


def notes(language: str) -> list[Path]:
    """Notes servies : hors propositions et modèle."""
    _, inbox, templates = FOLDERS[language]
    return [p for p in vault(language).rglob("*.md") if inbox not in p.parts and templates[-1] not in p.parts]


def proposals(language: str) -> list[Path]:
    return list((vault(language) / FOLDERS[language][1]).glob("*.md"))


def header(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8").split("---\n")[1])


# --- K1 : contenu ------------------------------------------------------------------------------


@BOTH
def test_trente_sept_notes_cinq_domaines(language: str) -> None:
    """K1 : 37 notes, 5 domaines avec leur hub au même nom, le dossier système, 2 propositions."""
    root, system = vault(language), FOLDERS[language][0]
    hubs = LANGUAGES[language]["hubs"]
    found = notes(language)
    assert len(found) == 37
    for folder, hub in hubs.items():
        assert header(root / folder / f"{hub}.md")["type"] == "hub"
    assert {p.parent.name for p in found} == {*hubs, system}
    assert {p.name for p in (root / system).glob("*.md")} == {LANGUAGES[language]["wake"][0], "index.md", "log.md"}
    assert len(proposals(language)) == 2


@BOTH
def test_en_tetes_et_encodage(language: str) -> None:
    """K1 : en-tête complet, UTF-8 sans BOM, fins de ligne \\n, retour à la ligne final."""
    for path in [*notes(language), *proposals(language)]:
        data = path.read_bytes()
        assert not data.startswith(b"\xef\xbb\xbf") and b"\r" not in data and data.endswith(b"\n"), path
        fields = header(path)
        assert fields["format"] == 1 and fields["title"] and fields["type"] and fields["summary"], path


def test_meme_coffre_dans_les_deux_langues() -> None:
    """K1 : Alex est la traduction de Camille : mêmes types, auteurs et âges, note par note."""
    def shape(language: str) -> list[tuple]:
        return sorted((n["type"], n["author"], n["age"], n["links"], n["stale"]) for n in demo_data(language)["nodes"])

    assert shape("fr") == shape("en")


# --- K2 : lint ---------------------------------------------------------------------------------


@BOTH
def test_lint_seulement_les_deux_perimees(language: str) -> None:
    """K2 : le seul problème du coffre, ce sont les deux notes périmées voulues."""
    config = replace(example_config(language), known_domains=frozenset(LANGUAGES[language]["hubs"]))
    problems = lint.check(config, reference_date()).problems
    assert sorted((p.kind, p.path) for p in problems) == [("stale", path) for path in LANGUAGES[language]["stale"]]


# --- K3 : de quoi montrer pendant la visite -----------------------------------------------------


@BOTH
def test_de_quoi_montrer(language: str) -> None:
    """K3 : liens entre domaines, notes de Claude, types variés, notes anciennes non périmées."""
    data = demo_data(language)
    system = FOLDERS[language][0]
    domain = {n["id"]: n["domain"] for n in data["nodes"]}
    between = [l for l in data["links"] if domain[l["source"]] != domain[l["target"]]
               and system not in (domain[l["source"]], domain[l["target"]])]
    assert between
    assert sum(n["author"] == "claude" for n in data["nodes"]) >= 5
    kinds = {n["type"] for n in data["nodes"]}
    assert len(kinds - {"hub", "log"}) >= 6 and "person" in kinds
    old_kept = [n for n in data["nodes"] if n["age"] >= 180 and not n["stale"]]
    assert {n["type"] for n in old_kept} >= {"decision", "preference"}


# --- K4 : décalage des dates -----------------------------------------------------------------------


def test_decaler_les_dates() -> None:
    """K4 : chaque date avance ; une fausse date reste ; zéro ne change rien."""
    text = "updated: 2026-12-11\n- 2026-12-31 — journal\n2026-12-10 101500 Levain.md\n2026-13-45 20261211"
    assert shift_text(text, 30) == (
        "updated: 2027-01-10\n- 2027-01-30 — journal\n2027-01-09 101500 Levain.md\n2026-13-45 20261211"
    )
    assert shift_text(text, 0) == text
    assert shift_text("2026-03-01", -1) == "2026-02-28"


def test_copie_decalee_garde_les_ages() -> None:
    """K4 : une copie décalée d'un an garde les mêmes âges, donc les mêmes couleurs."""
    note = (vault("fr") / "voyages" / "Islande.md").read_text(encoding="utf-8")
    moved = shift_text(note, 365)
    assert "updated: 2026-05-27" in note and "updated: 2027-05-27" in moved  # 200 jours avant la référence


# --- K5 : lectures inventées ----------------------------------------------------------------------


@BOTH
def test_lectures_inventees(language: str) -> None:
    """K5 : chaque lecture vise une note qui existe, avec un mode connu et un âge en minutes."""
    reads = example_reads(language)
    assert reads
    for item in reads:
        assert (vault(language) / item["path"]).is_file(), item
        assert item["mode"] in ("stdio", "http") and item["tokens"] > 0 and 0 <= item["ago_minutes"] < 120


# --- K6 : démo tirée du coffre -----------------------------------------------------------------------


def test_demo_identique_au_coffre() -> None:
    """K6 : demo-data.js livré = ce que produit scripts/build_demo.py (relancer le script sinon)."""
    shipped = (WEB_DIR / "demo-data.js").read_text(encoding="utf-8")
    assert shipped == demo_script("fr"), "demo-data.js n'est plus à jour : uv run python scripts/build_demo.py"


def test_demo_sans_note_piege() -> None:
    """K6 : les pièges de sécurité restent dans les tests, pas dans le coffre d'exemple."""
    shipped = (WEB_DIR / "demo-data.js").read_text(encoding="utf-8")
    assert "<script" not in shipped and "onerror" not in shipped


# --- K7 : personne inventée -----------------------------------------------------------------------


@BOTH
def test_personne_inventee(language: str) -> None:
    """K7 : le Réveil le dit ; rien de réel dans le coffre."""
    name, sentence = LANGUAGES[language]["wake"]
    assert sentence in (vault(language) / FOLDERS[language][0] / name).read_text(encoding="utf-8")
    everything = "".join(p.read_text(encoding="utf-8") for p in vault(language).rglob("*.md"))
    for real in ("E:\\", "C:\\", "Users", "@", "Racine"):
        assert real not in everything, real


# --- K8 : aucun français dans le coffre anglais ----------------------------------------------------

FRENCH_LETTERS = re.compile(r"[àâäçéèêëîïôöùûüÿœæÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸŒÆ«»]")
# Mots français courants qui n'existent pas en anglais (« note », « pain », « four » existent en anglais).
FRENCH_WORDS = {
    "le", "la", "les", "des", "une", "et", "est", "pour", "avec", "dans", "sur", "pas", "qui", "que", "du", "au",
    "aux", "ce", "cette", "mon", "mes", "je", "tu", "il", "elle", "nous", "vous", "sont", "par", "de", "en",
    "voir", "aussi", "chaque", "jours", "mois", "fait", "coffre", "domaine", "valider", "systeme", "modeles",
}


def test_coffre_anglais_sans_francais() -> None:
    """K8 : ni lettre accentuée française, ni guillemets français, ni mot français courant, ni dossier français."""
    root = vault("en")
    for path in root.rglob("*"):
        relative = path.relative_to(root).as_posix()
        assert not FRENCH_LETTERS.search(relative), relative
        assert not FRENCH_WORDS & set(re.findall(r"[a-z]+", relative.lower())), relative
        if path.suffix != ".md":
            continue
        text = path.read_text(encoding="utf-8")
        letters = FRENCH_LETTERS.findall(text)
        assert not letters, (relative, letters)
        words = FRENCH_WORDS & set(re.findall(r"[a-z]+", text.lower()))
        assert not words, (relative, words)


def test_le_detecteur_attrape_le_francais() -> None:
    """K8 : le détecteur n'est pas aveugle : sur le coffre français, il trouve accents et mots."""
    text = (vault("fr") / "cuisine" / "Levain.md").read_text(encoding="utf-8")
    assert FRENCH_LETTERS.search(text)
    assert FRENCH_WORDS & set(re.findall(r"[a-z]+", text.lower()))
    assert FRENCH_WORDS & {"systeme"}  # un dossier « _systeme » serait refusé


# --- K13 : livré avec le programme -----------------------------------------------------------------


def test_dans_le_paquet() -> None:
    """K13 : coffre d'exemple et langues sous src/radastra, donc dans le paquet installé depuis PyPI."""
    import radastra
    from radastra.i18n import LOCALES_DIR

    package = Path(radastra.__file__).resolve().parent
    for folder in (EXAMPLE_ROOT, LOCALES_DIR):
        assert folder.is_relative_to(package) and folder.is_dir(), folder
    assert (LOCALES_DIR / "fr.json").is_file() and (LOCALES_DIR / "en.json").is_file()
