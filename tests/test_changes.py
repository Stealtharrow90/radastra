"""Modifications proposées sur une note existante (section 32, Z1 à Z8)."""

from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from mcp.client import Client

from radastra import changes, validate
from radastra.config import Config
from radastra.i18n import set_language
from radastra.inbox import MAX_BODY, ProposalRefused, pending_proposals
from radastra.server import build_server

NOW = datetime(2026, 12, 25, 10, 15, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 26)
NOTE = ('---\ntitle: Levain\nsummary: "Nourri tous les deux jours."\nauthor: me\nupdated: 2026-12-01\n---\n'
        "# Levain\n\nDémarré en septembre.\n- Nourrir tous les deux jours.\n- Au frigo la semaine.\n\nFin.\nFin.\n")
OLD, NEW = "- Nourrir tous les deux jours.", "- Nourrir tous les jours."


@pytest.fixture
def config(tmp_path: Path) -> Config:
    set_language("fr")
    root = tmp_path / "coffre"
    (root / "cuisine").mkdir(parents=True)
    (root / "prive").mkdir()
    (root / "_systeme").mkdir()
    (root / "_systeme" / "log.md").write_text("# Journal\n", encoding="utf-8")
    (root / "cuisine" / "Levain.md").write_text(NOTE, encoding="utf-8")
    (root / "prive" / "Secret.md").write_text(NOTE, encoding="utf-8")
    return Config(vault_path=root.resolve())


def note(config: Config) -> Path:
    return config.vault_path / "cuisine" / "Levain.md"


def propose(config: Config, old: str = OLD, new: str = NEW, **more) -> str:
    return changes.propose_change(config, more.pop("path", "cuisine/Levain.md"), "Il monte mieux ainsi.",
                                  old, new, now=NOW, **more)


def seen(config: Config, name: str) -> dict:
    """Ce que la fenêtre renvoie au clic : les empreintes de ce qu'elle a montré."""
    (item,) = [i for i in pending_proposals(config)["items"] if i["file"] == name]
    return {"version": item["version"], "note": item.get("change", {}).get("version", "")}


def keep(config: Config, name: str, view: dict | None = None, **more) -> dict:
    return validate.keep_proposal(config, name, "", today=TODAY, correction=view or seen(config, name), **more)


def shown(config: Config) -> dict:
    (item,) = pending_proposals(config)["items"]
    return item


def test_proposer_ne_change_pas_la_note(config: Config) -> None:
    """Z1 : un fichier dans la boîte, la note intacte."""
    name = propose(config, local=True)
    assert name == "2026-12-25 101500 Levain.md"
    assert note(config).read_text(encoding="utf-8") == NOTE
    text = (config.vault_path / config.inbox_folder / name).read_text(encoding="utf-8")
    assert "assistant de cet ordinateur" in text and "path: cuisine/Levain.md" in text


@pytest.mark.parametrize("old, new, more", [
    ("Absent", "x", {}), ("Fin.", "x", {}), ("author: me", "author: claude", {}),
    ("", "x", {}), ("", "", {}), ("  \n", "", {"new_summary": "Autre"}), (OLD, OLD, {}),
    (OLD, "x" * (MAX_BODY + 1), {}), (OLD, "\ud800", {}), (OLD, NEW, {"new_summary": "deux\nlignes"}),
    (OLD, NEW, {"path": "cuisine/Absente.md"}), (OLD, NEW, {"path": "../coffre/cuisine/Levain.txt"}),
    ("", "", {"new_summary": "Nourri tous les deux jours."}),
])
def test_refus(config: Config, old: str, new: str, more: dict) -> None:
    """Z2, Z3 : passage absent, répété, vide, dans l'en-tête, trop long… rien n'est déposé."""
    with pytest.raises(ProposalRefused):
        propose(config, old, new, **more)
    assert pending_proposals(config)["items"] == []


def test_domaine_cache_a_distance(config: Config) -> None:
    """Z4 : une note invisible à distance reçoit la même réponse qu'une note absente."""
    from dataclasses import replace

    remote = replace(config, visible_domains=frozenset({"cuisine"}))
    messages = []
    for path in ("prive/Secret.md", "prive/Absente.md"):
        with pytest.raises(ProposalRefused) as error:
            propose(remote, path=path)
        messages.append(str(error.value).replace(path, ""))
    assert messages[0] == messages[1]


def test_avant_et_apres(config: Config) -> None:
    """Z5 : lignes entières, contexte autour, tout ce qui change est montré."""
    propose(config, "tous les deux jours.\n- Au frigo", "tous les jours.\n- Au frais", new_summary="Nourri chaque jour.")
    change = shown(config)["change"]
    assert change["status"] == "ready"
    assert [(r["kind"], r["text"]) for r in change["rows"]] == [
        ("same", ""), ("same", "Démarré en septembre."),
        ("old", "- Nourrir tous les deux jours."), ("old", "- Au frigo la semaine."),
        ("new", "- Nourrir tous les jours."), ("new", "- Au frais la semaine."),
        ("same", ""), ("same", "Fin.")]
    assert (change["old_summary"], change["new_summary"]) == ("Nourri tous les deux jours.", "Nourri chaque jour.")


def test_ajout_et_retrait(config: Config) -> None:
    """Z5 : un ajout ne montre que la ligne ajoutée ; un retrait, que les lignes retirées."""
    propose(config, OLD, OLD + "\n- Farine de seigle.")
    rows = shown(config)["change"]["rows"]
    assert [r["text"] for r in rows if r["kind"] == "new"] == ["- Farine de seigle."]
    assert not [r for r in rows if r["kind"] == "old"]
    keep(config, shown(config)["file"])
    propose(config, OLD + "\n", "")
    rows = shown(config)["change"]["rows"]
    assert [r["text"] for r in rows if r["kind"] == "old"] == [OLD]
    assert not [r for r in rows if r["kind"] == "new"]


def test_appliquer(config: Config) -> None:
    """Z7 : texte, résumé et date changés, tout le reste intact ; journal ; boîte vidée."""
    name = propose(config, new_summary='Dit : "chaque jour" \\1')
    result = keep(config, name)
    assert result == {"status": "kept", "path": "cuisine/Levain.md", "log": True, "changed": True}
    expected = (NOTE.replace(OLD, NEW).replace("2026-12-01", "2026-12-26")
                .replace('"Nourri tous les deux jours."', '"Dit : \\"chaque jour\\" \\\\1"'))
    assert note(config).read_text(encoding="utf-8") == expected
    assert pending_proposals(config)["items"] == []
    assert "[[Levain]] : modification" in (config.vault_path / "_systeme" / "log.md").read_text(encoding="utf-8")


def test_resume_seul_et_resume_impossible(config: Config) -> None:
    """Z3 : le résumé seul peut changer ; sur plusieurs lignes, il est refusé."""
    keep(config, propose(config, "", "", new_summary="Neuf."))
    assert 'summary: "Neuf."' in note(config).read_text(encoding="utf-8")
    note(config).write_text(NOTE.replace('"Nourri tous les deux jours."', ">\n  Sur deux\n  lignes."), encoding="utf-8")
    with pytest.raises(ProposalRefused):
        propose(config, new_summary="Neuf.")


@pytest.mark.parametrize("later, status, reason", [
    (NOTE.replace(OLD, "- Nourrir le samedi."), "stale", "stale"),
    (NOTE + OLD + "\n", "stale", "stale"),
    (NOTE.replace("Nourri tous", "Vu tous"), "stale", "stale"),
    (None, "missing", "note_missing"),
])
def test_note_changee_depuis(config: Config, later: str | None, status: str, reason: str) -> None:
    """Z6 : rien n'est écrit, la proposition reste ; elle peut encore être refusée."""
    name = propose(config, new_summary="Neuf.")
    if later is None:
        note(config).unlink()
    else:
        note(config).write_text(later, encoding="utf-8")
    assert shown(config)["change"]["status"] == status
    assert keep(config, name) == {"status": "refused", "reason": reason}
    if later is not None:
        assert note(config).read_text(encoding="utf-8") == later
    assert validate.refuse_proposal(config, name)["status"] == "moved"


def test_changee_ailleurs_s_applique(config: Config) -> None:
    """Z6 : un changement à un autre endroit de la note est gardé."""
    name = propose(config)
    note(config).write_text(NOTE.replace("Démarré", "Commencé"), encoding="utf-8")
    assert keep(config, name)["status"] == "kept"
    text = note(config).read_text(encoding="utf-8")
    assert "Commencé" in text and NEW in text


def test_deux_modifications_de_la_meme_note(config: Config) -> None:
    """Z6 : deux propositions qui ne se touchent pas s'appliquent l'une après l'autre."""
    first, second = propose(config), propose(config, "- Au frigo la semaine.", "- Au frais.")
    assert keep(config, first)["status"] == keep(config, second)["status"] == "kept"
    assert NEW + "\n- Au frais." in note(config).read_text(encoding="utf-8")


def test_secret(config: Config) -> None:
    """Z8 : ce qui ressemble à un secret demande une confirmation."""
    name = propose(config, new=OLD + "\nmot de passe : Tr0ub4dor&3xyz")
    assert shown(config)["sensitive"]
    assert keep(config, name)["status"] == "sensitive"
    assert note(config).read_text(encoding="utf-8") == NOTE
    assert keep(config, name, confirmed=True)["status"] == "kept"


@pytest.mark.parametrize("change", ["3", "[a]", "{path: [x]}", "{path: ../dehors.md, old: a, new: b}", "{}"])
def test_proposition_modifiee_a_la_main(config: Config, change: str) -> None:
    """Z8 : en-tête mal formé ou chemin hors du coffre : listé, jamais appliqué."""
    propose(config)
    (path,) = (config.vault_path / config.inbox_folder).glob("*.md")
    path.write_text(f"---\ntitle: X\nchange: {change}\n---\ntexte\n", encoding="utf-8")
    (config.vault_path.parent / "dehors.md").write_text("a", encoding="utf-8")
    assert shown(config)["file"] == path.name
    assert keep(config, path.name)["status"] == "refused"
    assert (config.vault_path.parent / "dehors.md").read_text(encoding="utf-8") == "a"


def test_retrait_impossible_remet_la_note(config: Config, monkeypatch) -> None:
    """Z7 : si la proposition ne peut pas être retirée, la note reprend son texte."""
    name = propose(config)
    original = Path.unlink

    def refuse(self, *args, **kwargs):
        if self.name == name:
            raise PermissionError(self)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", refuse)
    assert keep(config, name) == {"status": "refused", "reason": "failed"}
    assert note(config).read_text(encoding="utf-8") == NOTE


@pytest.mark.anyio
@pytest.mark.parametrize("remote", [False, True])
async def test_outil(config: Config, remote: bool) -> None:
    """Z1 : même outil en local et à distance ; un refus est un message, pas une erreur."""
    async with Client(build_server(config, remote=remote)) as client:
        done = await client.call_tool("memory_update", {
            "path": "cuisine/Levain.md", "reason": "Plus souvent", "old_text": OLD, "new_text": NEW})
        refused = await client.call_tool("memory_update", {
            "path": "cuisine/Levain.md", "reason": "x", "old_text": "Absent", "new_text": "y"})
    assert "Levain.md" in done.content[0].text and "ne change pas" in done.content[0].text
    assert "pas dans le texte" in refused.content[0].text
    assert note(config).read_text(encoding="utf-8") == NOTE
    assert len(pending_proposals(config)["items"]) == 1


def test_note_changee_sous_les_yeux(config: Config) -> None:
    """Z7 : le passage est encore là, mais autour le sens a changé : on remontre avant d'écrire."""
    name = propose(config, "tous les deux jours.\n- Au", "tous les jours.\n- Au")
    view = seen(config, name)
    later = NOTE.replace("- Nourrir tous", "- Ne jamais nourrir tous")
    note(config).write_text(later, encoding="utf-8")
    assert keep(config, name, view) == {"status": "refused", "reason": "note_changed"}
    assert note(config).read_text(encoding="utf-8") == later
    assert keep(config, name)["status"] == "kept"  # après avoir relu


def test_proposition_reecrite_apres_affichage(config: Config) -> None:
    """Z7 : le fichier de la proposition a changé depuis : rien n'est écrit. Sans empreinte non plus."""
    name = propose(config)
    view = seen(config, name)
    path = config.vault_path / config.inbox_folder / name
    path.write_text(path.read_text(encoding="utf-8").replace("tous les jours", "PAS VU"), encoding="utf-8")
    assert keep(config, name, view) == {"status": "refused", "reason": "changed"}
    assert validate.keep_proposal(config, name, "", today=TODAY) == {"status": "refused", "reason": "changed"}
    assert note(config).read_text(encoding="utf-8") == NOTE


@pytest.mark.parametrize("summary", ["|\n\n  Un texte.", "un\n\n  deux", '"un\ndeux"', "un\n  deux", ">\n  un"])
def test_resume_sur_plusieurs_lignes(config: Config, summary: str) -> None:
    """Z3 : aucune forme de résumé sur plusieurs lignes ne casse l'en-tête."""
    text = NOTE.replace('"Nourri tous les deux jours."', summary)
    note(config).write_text(text, encoding="utf-8")
    with pytest.raises(ProposalRefused):
        propose(config, "", "", new_summary="Neuf.")
    assert note(config).read_text(encoding="utf-8") == text


@pytest.mark.parametrize("path", ["cuisine/../cuisine/Levain.md", "cuisine/./Levain.md"])
def test_chemin_ecrit_autrement(config: Config, path: str) -> None:
    """Z4 : le chemin gardé est celui de la galaxie, sinon la modification serait inapplicable."""
    name = propose(config, path=path)
    assert shown(config)["change"]["path"] == "cuisine/Levain.md"
    assert keep(config, name)["status"] == "kept"


def test_chemin_avec_d_autres_majuscules(config: Config) -> None:
    """Z4 : même chose là où le disque ignore les majuscules (Windows, macOS)."""
    if not (config.vault_path / "CUISINE" / "levain.md").exists():
        pytest.skip("disque sensible aux majuscules")
    name = propose(config, path="CUISINE/levain.md")
    assert name.endswith(" Levain.md")
    assert keep(config, name)["status"] == "kept"


def test_note_trop_longue(config: Config) -> None:
    """Z2 : refusé au dépôt, pas au moment d'appliquer."""
    from radastra.ui.reader import MAX_BODY as NOTE_MAX

    note(config).write_text(NOTE + "a" * NOTE_MAX, encoding="utf-8")
    with pytest.raises(ProposalRefused, match="trop longue"):
        propose(config)


def test_caractere_que_yaml_ne_garde_pas(config: Config) -> None:
    """Z2 : ce qui serait déposé n'est pas ce qui a été demandé : refus."""
    with pytest.raises(ProposalRefused):
        propose(config, new="a\x85b")


def test_secret_complete_au_milieu_d_une_ligne(config: Config) -> None:
    """Z8 : l'alerte lit les lignes entières, pas seulement le morceau ajouté."""
    note(config).write_text(NOTE + "mot de passe : a changer\n", encoding="utf-8")
    name = propose(config, "a changer", "Tr0ub4dor&3xyz")
    assert keep(config, name)["status"] == "sensitive"


def test_deux_notes_du_meme_nom(config: Config) -> None:
    """Z7 : le journal dit laquelle a été modifiée."""
    keep(config, propose(config))
    (config.vault_path / "cuisine" / "vieux").mkdir()
    (config.vault_path / "cuisine" / "vieux" / "Levain.md").write_text(NOTE, encoding="utf-8")
    keep(config, propose(config, path="cuisine/vieux/Levain.md"))
    log = (config.vault_path / "_systeme" / "log.md").read_text(encoding="utf-8")
    assert "[[Levain]]" in log and "[[cuisine/vieux/Levain|Levain]]" in log


def test_coffre_lu_une_seule_fois(config: Config, monkeypatch) -> None:
    """Z5 : dix modifications en attente ne relisent pas dix fois le coffre."""
    from radastra.ui import reader

    for _ in range(10):
        propose(config)
    calls = []
    original = reader.galaxy_paths
    monkeypatch.setattr(reader, "galaxy_paths", lambda c: calls.append(1) or original(c))
    assert len(pending_proposals(config)["items"]) == 10
    assert len(calls) == 1
