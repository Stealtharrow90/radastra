"""Coffres de départ livrés avec le code (section 14, B1 à B10), en français et en anglais."""

import re
import shutil
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml

from radastra import vault
from radastra.config import Config, ConfigError, find_config_path, load_config

ROOT = Path(__file__).resolve().parent.parent
STARTERS = ROOT / "src" / "radastra" / "starter_vault"


@dataclass(frozen=True)
class Starter:
    """Ce qu'un coffre de départ doit contenir, et les réglages qui vont avec."""

    lang: str
    system: str
    inbox: str
    templates: tuple[str, ...]
    # B4 : liste exacte. Tout fichier ajouté doit être relu, puis inscrit ici.
    files: tuple[str, ...]
    wake_up: str
    guide: str

    @property
    def path(self) -> Path:
        return STARTERS / self.lang

    @property
    def template(self) -> str:
        return "/".join(self.templates) + "/note.md"

    def config(self, vault_path: Path) -> Config:
        return Config(
            vault_path=vault_path.resolve(),
            system_folder=self.system,
            inbox_folder=self.inbox,
            templates_folder=self.templates,
        )


# Même position dans les deux listes = même fichier, traduit (B9).
FR = Starter(
    lang="fr",
    system="_systeme",
    inbox="_a_valider",
    templates=("_systeme", "modeles"),
    files=(
        ".gitattributes",
        ".gitignore",
        "_a_valider/.gitkeep",
        "_systeme/index.md",
        "_systeme/log.md",
        "_systeme/modeles/note.md",
        "_systeme/reveil.md",
        "explorations/Explorations.md",
        "explorations/Premiers pas.md",
    ),
    wake_up="_systeme/reveil.md",
    guide="explorations/Premiers pas.md",
)
EN = Starter(
    lang="en",
    system="_system",
    inbox="_inbox",
    templates=("_system", "templates"),
    files=(
        ".gitattributes",
        ".gitignore",
        "_inbox/.gitkeep",
        "_system/index.md",
        "_system/log.md",
        "_system/templates/note.md",
        "_system/wake-up.md",
        "explorations/Explorations.md",
        "explorations/Getting started.md",
    ),
    wake_up="_system/wake-up.md",
    guide="explorations/Getting started.md",
)
STARTER_LIST = (FR, EN)


@pytest.fixture(params=STARTER_LIST, ids=lambda s: s.lang)
def starter(request) -> Starter:
    return request.param


def relative_files(starter: Starter) -> set[str]:
    return {p.relative_to(starter.path).as_posix() for p in starter.path.rglob("*") if p.is_file()}


def notes(starter: Starter) -> list[Path]:
    return sorted(starter.path.rglob("*.md"))


def all_notes() -> list[tuple[Starter, Path]]:
    return [(s, p) for s in STARTER_LIST for p in notes(s)]


def header(text: str) -> dict:
    """En-tête YAML lu strictement : toute erreur fait échouer le test (B1)."""
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    assert match, "en-tête absent"
    data = yaml.safe_load(match.group(1))
    assert isinstance(data, dict)
    return data


def read(starter: Starter, name: str) -> str:
    return (starter.path / name).read_text(encoding="utf-8")


def test_langues_presentes() -> None:
    """Aucun coffre de départ oublié dans ce fichier de tests."""
    assert sorted(p.name for p in STARTERS.iterdir() if p.is_dir()) == sorted(s.lang for s in STARTER_LIST)


def test_liste_exacte_des_fichiers(starter: Starter) -> None:
    """B4 : aucun fichier de plus ou de moins que prévu."""
    assert relative_files(starter) == set(starter.files)


@pytest.mark.parametrize(
    ("starter", "path"), all_notes(), ids=lambda v: v.lang if isinstance(v, Starter) else v.name
)
def test_entete_valide(starter: Starter, path: Path) -> None:
    """B1."""
    data = header(path.read_text(encoding="utf-8"))
    assert data["format"] == 1
    for key in ("title", "type"):
        assert isinstance(data[key], str) and data[key].strip()
    assert "summary" in data
    if path.relative_to(starter.path).as_posix() != starter.template:
        assert isinstance(data["summary"], str) and data["summary"].strip()


def test_encodage(starter: Starter) -> None:
    """B2 : UTF-8 sans BOM, « \\n » seul, retour à la ligne final (fichiers non vides)."""
    for name in starter.files:
        raw = (starter.path / name).read_bytes()
        raw.decode("utf-8")
        assert not raw.startswith(b"\xef\xbb\xbf"), name
        assert b"\r" not in raw, name
        if raw:
            assert raw.endswith(b"\n"), name


def test_radastra_charge_le_coffre(starter: Starter, tmp_path: Path) -> None:
    """B3 : avec ses réglages, Radastra sert les notes, ni la boîte ni le modèle."""
    copy = tmp_path / "coffre"
    shutil.copytree(starter.path, copy)
    (copy / starter.inbox / "Proposition.md").write_text(
        "---\ntitle: Proposition\n---\nen attente\n", encoding="utf-8"
    )
    listed = {note.path: note for note in vault.list_notes(starter.config(copy))}
    assert starter.guide in listed
    assert starter.wake_up in listed
    assert not any(path.startswith(f"{starter.inbox}/") for path in listed)
    assert starter.template not in listed  # section 15, M1
    assert listed["explorations/Explorations.md"].domain == "explorations"


def test_fichiers_git(starter: Starter) -> None:
    """B5."""
    assert "* text=auto eol=lf" in read(starter, ".gitattributes").splitlines()
    assert ".obsidian/workspace.json" in read(starter, ".gitignore").splitlines()


def test_domaine_egal_au_dossier(starter: Starter) -> None:
    """B6 : notes rangées dans un dossier de domaine."""
    for path in notes(starter):
        folder = path.relative_to(starter.path).parts[0]
        if folder.startswith("_"):
            continue
        assert folder.isascii() and folder == folder.lower()
        assert header(path.read_text(encoding="utf-8"))["domain"] == folder


def test_modele_valide_apres_remplacement(starter: Starter) -> None:
    """B7 : l'en-tête reste valide une fois les variables d'Obsidian remplacées."""
    text = read(starter, starter.template)
    filled = text.replace("{{title}}", "Ma note : essai").replace("{{date:YYYY-MM-DD}}", "2026-01-31")
    data = header(filled)
    assert data["title"] == "Ma note : essai"
    assert str(data["updated"]) == "2026-01-31"
    assert str(data["valid_from"]) == "2026-01-31"


def test_liens_resolus(starter: Starter) -> None:
    """B8 : chaque lien wiki pointe vers un fichier du même coffre de départ."""
    names = {p.stem.casefold() for p in notes(starter)}
    for path in notes(starter):
        if path.relative_to(starter.path).as_posix() == starter.template:
            continue
        for target in re.findall(r"\[\[([^\]|#]+)", path.read_text(encoding="utf-8")):
            assert target.strip().casefold() in names, f"{path.name} : [[{target}]]"


# --- B9 : les deux langues restent jumelles --------------------------------------


def outline(text: str) -> dict:
    """Ce qui doit être identique entre deux traductions : propriétés, nombre de
    titres de chaque niveau, de liens, de lignes de liste et de citations."""
    data = header(text) if text.startswith("---\n") else {}
    lines = text.splitlines()
    return {
        "keys": list(data),
        "type": data.get("type"),
        "domain": data.get("domain"),
        "tags": len(data.get("tags") or []),
        "titles": [sum(1 for line in lines if line.startswith("#" * n + " ")) for n in (1, 2, 3)],
        "links": len(re.findall(r"\[\[", text)),
        "items": sum(1 for line in lines if re.match(r"\s*(- |\d+\. )", line)),
        "quotes": sum(1 for line in lines if line.startswith(">")),
    }


@pytest.mark.parametrize(("fr", "en"), list(zip(FR.files, EN.files)), ids=lambda name: name)
def test_parite(fr: str, en: str) -> None:
    """B9 : même structure dans les deux langues ; une section ajoutée d'un seul
    côté fait échouer ce test."""
    assert outline(read(FR, fr)) == outline(read(EN, en))


def test_reglages_anglais_documentes() -> None:
    """B10 : config.example.toml dit quels réglages va avec le coffre anglais."""
    example = (ROOT / "config.example.toml").read_text(encoding="utf-8")
    assert "starter_vault/en" in example
    for line in (
        f'system_folder = "{EN.system}"',
        f'inbox_folder = "{EN.inbox}"',
        f'templates_folder = "{"/".join(EN.templates)}"',
    ):
        assert line in example


# --- B4 : données personnelles -----------------------------------------------------

# Traces d'une machine ou d'une personne réelles, cherchées sans configuration.
PERSONAL_PATTERNS = {
    "chemin Windows": r"[A-Za-z]:[\\/]Users[\\/]",
    "chemin Linux": r"/home/\w",
    "chemin macOS": r"/Users/\w",
    "adresse e-mail": r"[\w.+-]+@[\w-]+\.[\w.]+",
}


def all_text(starters=STARTER_LIST) -> str:
    return "\n".join(
        p.read_text(encoding="utf-8") for s in starters for p in s.path.rglob("*") if p.is_file()
    )


@pytest.mark.parametrize("kind", sorted(PERSONAL_PATTERNS))
def test_aucune_trace_personnelle(kind: str) -> None:
    """B4, partie qui tourne partout."""
    assert not re.search(PERSONAL_PATTERNS[kind], all_text())


def fold(text: str) -> str:
    """Minuscules sans accents, pour comparer « Genève » et « geneve »."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def real_vault_terms(config: Config) -> set[str]:
    """Noms de domaines et titres de notes du coffre réel, sauf ceux que les coffres
    de départ partagent légitimement (dossiers système, explorations, réveil…)."""
    shared: set[str] = set()
    for starter, path in all_notes():
        shared |= {fold(path.stem), fold(header(path.read_text(encoding="utf-8"))["title"])}
    shared |= {fold(part) for s in STARTER_LIST for name in s.files for part in Path(name).parts}
    terms = {p.name for p in config.vault_path.iterdir() if p.is_dir() and not p.name.startswith(".")}
    terms |= {note.title for note in vault.list_notes(config)}
    terms |= {Path(note.path).stem for note in vault.list_notes(config)}
    return {fold(t) for t in terms if len(t) >= 4 and fold(t) not in shared}


def test_aucun_mot_du_coffre_reel() -> None:
    """B4 : rien du coffre réel de la personne qui lance les tests ne doit fuir ici.

    Les mots à chercher viennent de sa configuration au moment du test : ils ne
    sont jamais écrits dans le dépôt.
    """
    try:
        config = load_config(find_config_path())
    except ConfigError:
        pytest.skip("pas de configuration réelle sur cette machine")
    starters = {s.path.resolve() for s in STARTER_LIST}
    if not config.vault_path.is_dir() or config.vault_path.resolve() in starters:
        pytest.skip("pas de coffre réel sur cette machine")
    terms = real_vault_terms(config)
    assert terms, "aucun mot lu dans le coffre réel : le test ne vérifierait rien"
    text = fold(all_text())
    found = sorted(t for t in terms if re.search(rf"(?<!\w){re.escape(t)}(?!\w)", text))
    # On n'affiche que le nombre : les mots eux-mêmes sont personnels.
    assert not found, f"{len(found)} mot(s) du coffre réel trouvé(s) dans un coffre de départ"
