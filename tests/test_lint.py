"""Contrôle du coffre (section 19, H1 à H16)."""

from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
import yaml

from radastra import lint
from radastra.config import Config, ConfigError, load_config
from radastra.i18n import set_language

TODAY = date(2026, 12, 3)


@pytest.fixture(autouse=True)
def french():
    set_language("fr")


def write(root: Path, relative: str, body: str = "", raw: str | None = None, **meta) -> Path:
    """Écrit une note ; en-tête complet par défaut, `clé=None` retire une propriété."""
    path = root.joinpath(*relative.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    parts = relative.split("/")
    header = {
        "format": 1,
        "title": Path(relative).stem,
        "type": "project",
        "summary": "résumé",
        "updated": "2026-12-01",
        "domain": parts[0] if len(parts) > 1 else "",
    }
    header.update(meta)
    header = {key: value for key, value in header.items() if value is not None}
    if raw is None:
        raw = "---\n" + yaml.safe_dump(header, allow_unicode=True, sort_keys=False) + "---\n"
    path.write_text(raw + body, encoding="utf-8")
    return path


@pytest.fixture
def root(tmp_path: Path) -> Path:
    vault_dir = tmp_path / "coffre"
    vault_dir.mkdir()
    return vault_dir


def config_for(root: Path, **settings) -> Config:
    return Config(vault_path=root.resolve(), **settings)


def found(root: Path, kind: str, **settings) -> list[tuple[str, str]]:
    result = lint.check(config_for(root, **settings), TODAY)
    return [(p.path, p.detail) for p in result.problems if p.kind == kind]


def snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


# --- H1, H2 ----------------------------------------------------------------------


def test_coffre_sain_et_rien_modifie(root: Path) -> None:
    """H1 : « aucun problème », et aucun fichier écrit ni modifié."""
    write(root, "_systeme/reveil.md", "[[Sommaire]]")
    write(root, "jardin/Sommaire.md", "[[Bouture]]")
    write(root, "jardin/Bouture.md", "[[Sommaire]]")
    before = snapshot(root)
    text = lint.report(config_for(root, known_domains=frozenset({"jardin"})), TODAY)
    assert "Aucun problème" in text
    assert "3 notes relues" in text
    assert snapshot(root) == before


def test_boite_modeles_exclus_et_pieces_jointes(root: Path) -> None:
    """H2 : boîte et modèles non contrôlés ; un lien peut viser une pièce jointe ou la boîte."""
    write(root, "_a_valider/Proposition.md", "[[Inexistante]]")
    write(root, "_systeme/modeles/note.md", raw="---\ntitle: {{title}}\n---\n[[Rien]]")
    write(root, ".obsidian/Cachée.md", "[[Rien non plus]]")
    (root / "jardin").mkdir()
    (root / "jardin" / "photo.png").write_bytes(b"\x89PNG")
    write(root, "jardin/Note.md", "![[photo.png]] et [[Proposition]]")
    assert found(root, "broken") == []
    assert found(root, "header") == []


# --- H3, H4, H5 : liens --------------------------------------------------------


def test_liens_lus(root: Path) -> None:
    """H3 : code ignoré, intégration, texte affiché, section, propriété."""
    write(root, "jardin/Cible.md")
    write(root, "jardin/Section.md")
    write(root, "jardin/Prop.md")
    write(root, "jardin/Intégrée.md")
    body = (
        "```\n[[Dans un bloc]]\n```\n"
        "`[[En ligne]]` et [[Cible|texte affiché]] et [[Section#pH]] et [[#Ici]]\n"
        "~~~\n[[Autre bloc]]\n~~~\n![[Intégrée]]\n"
    )
    write(root, "jardin/Source.md", body, depends_on="[[Prop]]")
    assert found(root, "broken") == []
    orphans = {path for path, _ in found(root, "orphan")}
    assert orphans == {"jardin/Source.md"}  # toutes les cibles ont reçu leur lien


def test_resolution(root: Path) -> None:
    """H4 : casse ignorée, chemin partiel, cassé, ambigu."""
    write(root, "jardin/Pompe Eheim.md")
    write(root, "jardin/Idées.md")
    write(root, "aqua/Idées.md")
    write(root, "jardin/Source.md", "[[pompe eheim]] [[aqua/Idées|Idées]] [[Idées]] [[Fournisseurs]]")
    assert found(root, "broken") == [("jardin/Source.md", "[[Fournisseurs]]")]
    assert found(root, "ambiguous") == [("jardin/Source.md", "[[Idées]] vise 2 fichiers")]


def test_note_proche(root: Path) -> None:
    """H5 : apostrophe ou accents différents ; le lien reste cassé ; un seul signalement."""
    write(root, "_systeme/reveil.md")
    write(root, "aqua/Paramètres de l’eau.md")
    write(root, "aqua/Source.md", "[[Paramètres de l'eau]] [[Réveil]] [[Réveil]]")
    assert found(root, "broken") == [
        ("aqua/Source.md", "[[Paramètres de l'eau]], note proche : aqua/Paramètres de l’eau.md (apostrophe ou accents différents)"),
        ("aqua/Source.md", "[[Réveil]], note proche : _systeme/reveil.md (apostrophe ou accents différents)"),
    ]


# --- H6 : orphelines -------------------------------------------------------------


def test_orphelines(root: Path) -> None:
    write(root, "_systeme/reveil.md", "[[Hub]]")
    write(root, "jardin/Hub.md", "[[Hub]] [[Liée]]")  # un lien vers soi-même ne compte pas
    write(root, "jardin/Liée.md")
    write(root, "jardin/Oubliée.md", "[[Oubliée]]")
    assert found(root, "orphan") == [("jardin/Oubliée.md", "")]


# --- H7, H8 : péremption ---------------------------------------------------------


def test_perimees(root: Path) -> None:
    write(root, "jardin/Vieille.md", updated="2026-09-03")  # 91 jours
    write(root, "jardin/Limite.md", updated="2026-09-04")  # 90 jours : pas encore
    write(root, "jardin/Décision.md", updated="2020-01-01", type="decision")
    write(root, "jardin/Préférence.md", updated="2020-01-01", type="preference")
    assert found(root, "stale") == [("jardin/Vieille.md", "91 jours")]
    assert found(root, "stale", stale_days=30) == [
        ("jardin/Limite.md", "90 jours"),
        ("jardin/Vieille.md", "91 jours"),
    ]


def test_expiree_et_remplacee(root: Path) -> None:
    write(root, "jardin/Nouvelle.md")
    write(root, "jardin/Expirée.md", valid_until="2026-12-02")
    write(root, "jardin/Encore valable.md", valid_until="2026-12-03")
    write(root, "jardin/Ancienne.md", superseded_by="[[Nouvelle]]")
    write(root, "jardin/Actuelle.md", superseded_by="")
    assert found(root, "expired") == [("jardin/Expirée.md", "2026-12-02")]
    assert found(root, "superseded") == [("jardin/Ancienne.md", "[[Nouvelle]]")]


# --- H9, H10 : en-têtes ----------------------------------------------------------


def test_entetes_casses(root: Path) -> None:
    """H9 : sans en-tête, YAML illisible, pas en UTF-8 ; le contrôle continue."""
    write(root, "jardin/Sans.md", raw="# Juste un titre\n")
    write(root, "jardin/Cassée.md", raw="---\ntitle: Note : avec deux-points\nsummary: x\n---\n")
    (root / "jardin" / "Latin1.md").write_bytes("---\ntitle: Café\n---\n".encode("latin-1"))
    write(root, "jardin/Saine.md", "[[Fantôme]]")
    result = lint.check(config_for(root), TODAY)
    kinds = {(p.kind, p.path) for p in result.problems}
    assert ("header", "jardin/Sans.md") in kinds
    assert ("header", "jardin/Cassée.md") in kinds
    assert ("unreadable", "jardin/Latin1.md") in kinds
    assert ("broken", "jardin/Saine.md") in kinds
    assert result.notes == 4
    # Pas de « propriétés manquantes » en plus pour un en-tête déjà signalé.
    assert not any(p.kind == "missing" and p.path in ("jardin/Sans.md", "jardin/Cassée.md") for p in result.problems)


def test_proprietes_manquantes(root: Path) -> None:
    """H10."""
    write(root, "jardin/Incomplète.md", summary="", updated=None, format=None)
    write(root, "jardin/Date fausse.md", updated="bientôt")
    assert found(root, "missing") == [
        ("jardin/Date fausse.md", "updated n'est pas une date AAAA-MM-JJ"),
        ("jardin/Incomplète.md", "format, summary, updated"),
    ]


# --- H11 à H14 : domaines ---------------------------------------------------------


def test_domaine_different_du_dossier(root: Path) -> None:
    """H11 : écart signalé ; casse ignorée ; radastra et dossier système non contrôlés."""
    write(root, "aqua/Déplacée.md", domain="jardin")
    write(root, "aqua/Casse.md", domain="AQUA")
    write(root, "Radastra.md", domain="jardin")
    write(root, "_systeme/reveil.md", domain="tout")
    assert found(root, "domain") == [("aqua/Déplacée.md", "domain: jardin, dossier aqua")]


def test_relation_inconnue(root: Path) -> None:
    """H12."""
    write(root, "jardin/Cible.md")
    write(root, "jardin/Source.md", filmedFor="[[Cible]]", supplies=["[[Cible]]"], source="claude")
    assert found(root, "relation") == [("jardin/Source.md", "filmedFor")]


def test_dossiers_hors_domaines(root: Path) -> None:
    """H13 : dossier non déclaré ; système, boîte, exclus, « . » et dossiers sans note jamais."""
    write(root, "jardin/Note.md")
    write(root, "voyage/Note.md")
    write(root, "_systeme/reveil.md")
    write(root, "_a_valider/Proposition.md")
    (root / "images").mkdir()
    (root / "images" / "a.png").write_bytes(b"x")
    known = frozenset({"jardin", "voyages"})
    assert found(root, "folder", known_domains=known) == [("voyage/", "")]
    text = lint.report(config_for(root), TODAY)
    assert "aucun bloc [[domains]]" in text


def test_cloisonnement(root: Path) -> None:
    """H14 : dans les deux sens ; dossier système exempté ; autres domaines libres."""
    write(root, "cuisine/Recette.md", "[[Bouture]] [[Bac]]")
    write(root, "jardin/Bouture.md", "[[Recette]]")
    write(root, "aqua/Bac.md", "[[Bouture]]")
    write(root, "_systeme/reveil.md", "[[Recette]] [[Bouture]]")
    groups = (frozenset({"cuisine", "jardin"}),)
    assert found(root, "isolation", isolation=groups) == [
        ("cuisine/Recette.md", "lien vers jardin/Bouture.md"),
        ("jardin/Bouture.md", "lien vers cuisine/Recette.md"),
    ]
    assert found(root, "isolation") == []


# --- H15 : doublons ----------------------------------------------------------------


def test_doublons(root: Path) -> None:
    write(root, "jardin/Idées.md")
    write(root, "aqua/idees.md")
    write(root, "jardin/A.md", title="Pompe")
    write(root, "aqua/B.md", title="pompe")
    write(root, "jardin/Seule.md")
    assert found(root, "duplicate") == [
        ("aqua/B.md = jardin/A.md", ""),
        ("aqua/idees.md = jardin/Idées.md", ""),
    ]


# --- H16 : réglages ------------------------------------------------------------------


def config_file(tmp_path: Path, root: Path, extra: str) -> Path:
    path = tmp_path / "config.toml"
    path.write_text(f'[vault]\npath = "{root.as_posix()}"\n{extra}', encoding="utf-8")
    return path


def test_reglages_lus(tmp_path: Path, root: Path) -> None:
    extra = (
        '[lint]\nstale_days = 30\n'
        '[[domains]]\nid = "jardin"\n[[domains]]\nid = "cuisine"\n'
        '[[isolation]]\ndomains = ["Cuisine", "jardin"]\n'
    )
    config = load_config(config_file(tmp_path, root, extra))
    assert config.stale_days == 30
    assert config.known_domains == frozenset({"jardin", "cuisine"})
    assert config.isolation == (frozenset({"cuisine", "jardin"}),)
    default = load_config(config_file(tmp_path, root, ""))
    assert (default.stale_days, default.known_domains, default.isolation) == (90, None, ())


@pytest.mark.parametrize(
    "extra",
    [
        "[lint]\nstale_days = 0\n",
        "[lint]\nstale_days = 4000\n",
        "[lint]\nstale_days = true\n",
        '[lint]\nstale_days = "90"\n',
        '[[isolation]]\ndomains = ["cuisine"]\n',
        '[[isolation]]\ndomains = ["cuisine", "CUISINE"]\n',
        '[[isolation]]\ndomains = "cuisine, jardin"\n',
        "[[isolation]]\n",
        '[[domains]]\nlabel = "Sans id"\n',
        '[[domains]]\nid = ""\n',
    ],
)
def test_reglages_refuses(tmp_path: Path, root: Path, extra: str) -> None:
    with pytest.raises(ConfigError):
        load_config(config_file(tmp_path, root, extra))


def test_mode_distant_ignore(root: Path) -> None:
    """H2 : le contrôle relit tout le coffre, même si la config arrive filtrée."""
    write(root, "finances/Secret.md", "[[Absente]]")
    config = replace(config_for(root), visible_domains=frozenset({"jardin"}))
    assert [p.path for p in lint.check(config, TODAY).problems if p.kind == "broken"] == ["finances/Secret.md"]


def test_dossier_systeme_jamais_perime(root: Path) -> None:
    """H7, H10 : réveil, index, journal sans `updated` ou très vieux : rien à signaler."""
    write(root, "_systeme/log.md", updated=None)
    write(root, "_systeme/reveil.md", updated="2020-01-01")
    write(root, "_systeme/index.md", summary="")
    assert found(root, "stale") == []
    assert found(root, "missing") == [("_systeme/index.md", "summary")]
