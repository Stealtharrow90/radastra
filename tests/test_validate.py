"""Valider une proposition dans la fenêtre (section 25, V1 à V8)."""

import os
from datetime import date, datetime, timezone
from pathlib import Path

import frontmatter
import pytest

from radastra import validate
from radastra.config import Config
from radastra.inbox import pending_proposals, write_proposal
from radastra.ui import app

WEB = Path(app.__file__).resolve().parent / "web"
INBOX_JS = (WEB / "inbox.js").read_text(encoding="utf-8")
TODAY = date(2026, 12, 14)
NOW = datetime(2026, 12, 14, 10, 15, 0, tzinfo=timezone.utc)


@pytest.fixture
def config(tmp_path: Path) -> Config:
    """Petit coffre français : un domaine « cuisine », un journal, une boîte vide."""
    vault = tmp_path / "coffre"
    (vault / "_systeme").mkdir(parents=True)
    (vault / "_systeme" / "log.md").write_text("# Journal\n\n- première ligne\n", encoding="utf-8")
    (vault / "cuisine").mkdir()
    (vault / "cuisine" / "Pain.md").write_text("---\ntitle: Pain\n---\nTexte\n", encoding="utf-8")
    return Config(vault_path=vault.resolve())


def propose(config: Config, title: str = "Levain d'hiver", domain: str = "cuisine", body: str = "Nourrir plus souvent.") -> str:
    return write_proposal(config, title, "Résumé court.", body, domain, ["levain"], now=NOW)


def inbox(config: Config) -> Path:
    return config.vault_path / config.inbox_folder


# --- V1 : le nom vient de la liste de la boîte -------------------------------------------------------


@pytest.mark.parametrize("name", ["../cuisine/Pain.md", "cuisine/Pain.md", "absent.md", ".cache.md", "x.txt", 3, None])
def test_nom_hors_boite_refuse(config: Config, name) -> None:
    """V1 : seul un .md posé directement dans la boîte est accepté."""
    propose(config)
    before = sorted(p.as_posix() for p in config.vault_path.rglob("*"))
    assert validate.keep_proposal(config, name, "cuisine", today=TODAY) == {"status": "refused", "reason": "missing"}
    assert validate.refuse_proposal(config, name) == {"status": "refused", "reason": "missing"}
    assert sorted(p.as_posix() for p in config.vault_path.rglob("*")) == before


def test_boite_absente_pas_creee(config: Config) -> None:
    """V1 : sans boîte, rien n'est créé."""
    assert validate.keep_proposal(config, "x.md", "cuisine", today=TODAY)["reason"] == "missing"
    assert not inbox(config).exists()


def test_lien_refuse(config: Config) -> None:
    """V1 : un lien posé dans la boîte n'est jamais suivi."""
    propose(config)
    outside = config.vault_path.parent / "dehors.md"
    outside.write_text("---\ntitle: Dehors\n---\n", encoding="utf-8")
    try:
        os.symlink(outside, inbox(config) / "lien.md")
    except OSError:
        pytest.skip("liens symboliques non permis sur ce système")
    assert validate.keep_proposal(config, "lien.md", "cuisine", today=TODAY)["reason"] == "missing"


# --- V2 : domaine -----------------------------------------------------------------------------------


def test_domaines_du_coffre(config: Config) -> None:
    """V2 : dossiers de premier niveau au nom valide, sans boîte, dossier système ni dossiers exclus."""
    (config.vault_path / ".obsidian").mkdir()
    (config.vault_path / "Majuscules").mkdir()
    (config.vault_path / "jardin").mkdir()
    propose(config)
    assert validate.existing_domains(config) == ["cuisine", "jardin"]


@pytest.mark.parametrize("domain", ["", "Cuisine", "_systeme", "_a_valider", "a/b", "é", "x" * 65, None])
def test_domaine_refuse(config: Config, domain) -> None:
    """V2 : nom invalide ou dossier réservé : refus, rien ne change."""
    name = propose(config)
    assert validate.keep_proposal(config, name, domain, today=TODAY) == {"status": "refused", "reason": "domain"}
    assert (inbox(config) / name).is_file()


def test_nouveau_domaine_demande_confirmation(config: Config) -> None:
    """V2 : domaine absent du coffre : question d'abord, rien d'écrit ; oui : dossier créé."""
    name = propose(config, domain="jardin")
    assert validate.keep_proposal(config, name, "jardin", today=TODAY) == {"status": "new_domain", "domain": "jardin"}
    assert not (config.vault_path / "jardin").exists() and (inbox(config) / name).is_file()
    result = validate.keep_proposal(config, name, "jardin", True, today=TODAY)
    assert result["status"] == "kept" and (config.vault_path / "jardin" / "Levain d'hiver.md").is_file()


# --- V3 : la note gardée ----------------------------------------------------------------------------


def test_garder(config: Config) -> None:
    """V3, V5 : note dans le domaine choisi, en-tête mis à jour, texte recopié, proposition retirée, journal."""
    name = propose(config)
    result = validate.keep_proposal(config, name, "cuisine", today=TODAY)
    assert result == {"status": "kept", "path": "cuisine/Levain d'hiver.md", "log": True}
    note = config.vault_path / "cuisine" / "Levain d'hiver.md"
    raw = note.read_bytes()
    assert b"\nupdated: 2026-12-14\n" in raw
    assert b"\r" not in raw and raw.endswith(b"\n") and not raw.startswith(b"\xef\xbb\xbf")
    post = frontmatter.loads(raw.decode("utf-8"))
    assert post["status"] == "active" and post["domain"] == "cuisine" and post["updated"] == TODAY
    assert post["author"] == "claude" and post["tags"] == ["levain"] and post["summary"] == "Résumé court."
    assert post.content == "# Levain d'hiver\n\nNourrir plus souvent."
    assert not (inbox(config) / name).exists()
    assert pending_proposals(config)["items"] == []
    log = (config.vault_path / "_systeme" / "log.md").read_text(encoding="utf-8")
    assert log.endswith("- 2026-12-14 — [[Levain d'hiver]] : proposition de Claude gardée depuis «\u00a0À valider\u00a0» (domaine cuisine)\n")


def test_domaine_change_par_la_personne(config: Config) -> None:
    """V2, V3 : le domaine choisi dans la fenêtre remplace celui de la proposition."""
    (config.vault_path / "jardin").mkdir()
    name = propose(config, domain="")
    validate.keep_proposal(config, name, "jardin", today=TODAY)
    assert frontmatter.load(config.vault_path / "jardin" / "Levain d'hiver.md")["domain"] == "jardin"


@pytest.mark.parametrize("text", ["pas d'en-tête\n", "---\n[cassé\n---\n", "---\ntitle: a/b\n---\n", "---\n- liste\n---\n"])
def test_entete_illisible(config: Config, text: str) -> None:
    """V3 : en-tête cassé ou titre refusé : refus, rien ne change."""
    inbox(config).mkdir()
    (inbox(config) / "x.md").write_text(text, encoding="utf-8")
    assert validate.keep_proposal(config, "x.md", "cuisine", today=TODAY) == {"status": "refused", "reason": "invalid"}
    assert (inbox(config) / "x.md").is_file()


# --- V4 : titre déjà pris ---------------------------------------------------------------------------


def test_titre_deja_pris(config: Config) -> None:
    """V4 : une note du même nom, ailleurs dans le coffre et en d'autres majuscules : refus."""
    (config.vault_path / "jardin").mkdir()
    (config.vault_path / "jardin" / "PAIN.md").write_text("x", encoding="utf-8")
    name = propose(config, title="Pain")
    assert validate.keep_proposal(config, name, "cuisine", today=TODAY) == {"status": "refused", "reason": "exists"}
    assert (inbox(config) / name).is_file()


def test_meme_titre_dans_la_boite_ne_compte_pas(config: Config) -> None:
    """V4 : deux propositions du même titre : la première gardée, la seconde refusée ensuite."""
    first = propose(config)
    second = write_proposal(config, "Levain d'hiver", "Autre.", "x", "cuisine", now=NOW)
    assert validate.keep_proposal(config, first, "cuisine", today=TODAY)["status"] == "kept"
    assert validate.keep_proposal(config, second, "cuisine", today=TODAY)["reason"] == "exists"


# --- V5 : journal -----------------------------------------------------------------------------------


def test_sans_journal(config: Config) -> None:
    """V5 : journal absent : la note est gardée, la fenêtre le dit."""
    (config.vault_path / "_systeme" / "log.md").unlink()
    result = validate.keep_proposal(config, propose(config), "cuisine", today=TODAY)
    assert result["status"] == "kept" and result["log"] is False


def test_journal_sans_retour_final(config: Config) -> None:
    """V5 : la ligne commence sur une nouvelle ligne même si le journal ne finit pas par un saut."""
    log = config.vault_path / "_systeme" / "log.md"
    log.write_bytes(b"- fin")
    validate.keep_proposal(config, propose(config), "cuisine", today=TODAY)
    assert log.read_text(encoding="utf-8").splitlines()[1].startswith("- 2026-12-14 — [[Levain d'hiver]]")


# --- V6 : jamais les deux à la fois -----------------------------------------------------------------


def test_retrait_impossible_note_retiree(config: Config, monkeypatch) -> None:
    """V6 : si la proposition ne peut pas quitter la boîte, la note et le dossier créé sont retirés."""
    name = propose(config, domain="jardin")
    real = Path.unlink

    def blocked(self, *args, **kwargs):
        if self.name == name:
            raise PermissionError(self)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", blocked)
    assert validate.keep_proposal(config, name, "jardin", True, today=TODAY) == {"status": "refused", "reason": "failed"}
    assert not (config.vault_path / "jardin").exists()
    assert (inbox(config) / name).is_file()


def test_ecriture_impossible(config: Config, monkeypatch) -> None:
    """V6 : la note ne peut pas être écrite : rien ne change."""
    name = propose(config)
    import builtins

    real_open = builtins.open

    def refusing(path, mode="r", *args, **kwargs):
        if "x" in mode:
            raise PermissionError(path)
        return real_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", refusing)
    assert validate.keep_proposal(config, name, "cuisine", today=TODAY)["reason"] == "failed"
    assert (inbox(config) / name).is_file() and not (config.vault_path / "cuisine" / "Levain d'hiver.md").exists()


def test_actualiser_sans_vol() -> None:
    """V6 : « Actualiser la galaxie » recharge sans vol d'ouverture et rouvre « À valider »."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "var arrival = introFlight && !quiet ? flight(INTRO_MS) : 0;" in galaxy
    assert "if (!introFlight || quiet) {" in galaxy
    assert 'window.sessionStorage.setItem(RELOAD_KEY, "1");' in INBOX_JS
    assert "if (reloaded) open(true);" in INBOX_JS


# --- V7 : refuser -----------------------------------------------------------------------------------


def test_refuser(config: Config) -> None:
    """V7 : rangée dans refusees/, jamais supprimée, plus listée ni comptée."""
    name = propose(config)
    assert validate.refuse_proposal(config, name) == {"status": "moved", "folder": "_a_valider/refusees"}
    assert (inbox(config) / "refusees" / name).is_file() and not (inbox(config) / name).exists()
    assert pending_proposals(config)["items"] == []
    for _ in range(50):  # la limite de 50 (W8) ne compte pas les refus
        validate.refuse_proposal(config, propose(config))
    propose(config)


def test_refus_sans_ecraser(config: Config) -> None:
    """V7 : un refus du même nom reçoit un suffixe."""
    name = propose(config)
    (inbox(config) / "refusees").mkdir()
    (inbox(config) / "refusees" / name).write_text("ancien", encoding="utf-8")
    validate.refuse_proposal(config, name)
    assert (inbox(config) / "refusees" / name).read_text(encoding="utf-8") == "ancien"
    assert (inbox(config) / "refusees" / (Path(name).stem + " (2).md")).is_file()


def test_refus_coffre_anglais(tmp_path: Path) -> None:
    """V7 : coffre anglais : dossier « refused »."""
    vault = tmp_path / "vault"
    (vault / "_system").mkdir(parents=True)
    config = Config(vault_path=vault.resolve(), system_folder="_system", inbox_folder="_inbox")
    name = write_proposal(config, "Idea", "Short.", "x", "", now=NOW)
    assert validate.refuse_proposal(config, name) == {"status": "moved", "folder": "_inbox/refused"}


def test_refuser_deux_clics() -> None:
    """V7 : premier clic : « Confirmer le refus » ; le second doit venir dans les 6 secondes."""
    assert "var CONFIRM_MS = 6000;" in INBOX_JS
    assert "refuse.textContent = texts.inbox_refuse_confirm;" in INBOX_JS


# --- Page -------------------------------------------------------------------------------------------


def test_page_boutons_et_domaine() -> None:
    """V2, V8 : choix du domaine et boutons seulement avec une vraie boîte (pas sur la démo)."""
    assert "if (data.domains && !item.too_big) box.appendChild(actions(item, data, { heading: heading, view: view }));" in INBOX_JS
    assert "keep.disabled = !select.value;" in INBOX_JS
    assert "texts.inbox_new_domain.replace" in INBOX_JS
    assert "innerHTML" not in INBOX_JS  # E7 : du texte, jamais du HTML


def test_get_inbox_donne_les_domaines(config: Config) -> None:
    """V2 : le pont ajoute les domaines du coffre à la liste de la boîte."""
    propose(config)
    data = app.Bridge(config).get_inbox()
    assert data["domains"] == ["cuisine"] and len(data["items"]) == 1


# --- V9, V10 : corriger avant de garder --------------------------------------------------------------


def opened(config: Config, name: str) -> dict:
    """La proposition telle que la fenêtre l'a reçue (avec son empreinte)."""
    return next(item for item in pending_proposals(config)["items"] if item["file"] == name)


def fix(config: Config, name: str, title: str | None = None, body: str | None = None, version: str | None = None) -> dict:
    item = opened(config, name)
    return {"title": item["title"] if title is None else title, "body": item["body"] if body is None else body,
            "version": item["version"] if version is None else version}


def test_correction_titre_et_texte(config: Config) -> None:
    """V9 : la note gardée prend le titre et le texte corrigés ; « # ancien titre » suit le nouveau titre."""
    name = propose(config, body="Nourrir plus souvent.")
    correction = fix(config, name, title="Levain en hiver", body="# Levain d'hiver\n\nNourrir deux fois par jour.\r\n")
    result = validate.keep_proposal(config, name, "cuisine", today=TODAY, correction=correction)
    assert result == {"status": "kept", "path": "cuisine/Levain en hiver.md", "log": True}
    note = config.vault_path / "cuisine" / "Levain en hiver.md"
    post = frontmatter.loads(note.read_text(encoding="utf-8"))
    assert post["title"] == "Levain en hiver" and post["status"] == "active" and post["author"] == "claude"
    assert post.content == "# Levain en hiver\n\nNourrir deux fois par jour."
    assert b"\r" not in note.read_bytes()
    assert not (inbox(config) / name).exists()
    log = (config.vault_path / "_systeme" / "log.md").read_text(encoding="utf-8")
    assert log.endswith("- 2026-12-14 — [[Levain en hiver]] : proposition de Claude corrigée puis gardée"
                        " depuis « À valider » (domaine cuisine)\n")


def test_correction_autre_premier_titre_inchange(config: Config) -> None:
    """V9 : un premier titre différent de l'ancien titre n'est pas touché."""
    name = propose(config)
    correction = fix(config, name, title="Autre", body="# Mon titre à moi\nTexte")
    validate.keep_proposal(config, name, "cuisine", today=TODAY, correction=correction)
    assert frontmatter.loads((config.vault_path / "cuisine" / "Autre.md").read_text(encoding="utf-8")).content \
        == "# Mon titre à moi\nTexte"


def test_sans_correction_texte_tel_quel(config: Config) -> None:
    """V9 : sans correction, le journal garde la ligne habituelle."""
    name = propose(config)
    validate.keep_proposal(config, name, "cuisine", today=TODAY)
    log = (config.vault_path / "_systeme" / "log.md").read_text(encoding="utf-8")
    assert "corrigée" not in log and "[[Levain d'hiver]]" in log


@pytest.mark.parametrize("title", ["", "a/b", "fin.", " espace", "x" * 121, 3, ["liste"]])
def test_correction_titre_refuse(config: Config, title) -> None:
    """V10 : le titre corrigé passe les contrôles de memory_write (W5) ; refus avec le message traduit."""
    name = propose(config)
    before = sorted(p.as_posix() for p in config.vault_path.rglob("*"))
    result = validate.keep_proposal(config, name, "cuisine", today=TODAY, correction=fix(config, name, title=title))
    assert result["status"] == "refused" and result["reason"] == "title" and result["message"]
    assert sorted(p.as_posix() for p in config.vault_path.rglob("*")) == before


def test_correction_titre_deja_pris(config: Config) -> None:
    """V10 : le titre corrigé ne doit pas déjà exister (V4)."""
    name = propose(config)
    result = validate.keep_proposal(config, name, "cuisine", today=TODAY, correction=fix(config, name, title="pain"))
    assert result == {"status": "refused", "reason": "exists"}


def test_correction_proposition_changee(config: Config) -> None:
    """V10 : la proposition a changé depuis l'ouverture : refus, rien n'est écrit."""
    name = propose(config)
    correction = fix(config, name)
    (inbox(config) / name).write_text((inbox(config) / name).read_text(encoding="utf-8") + "ajout\n", encoding="utf-8")
    assert validate.keep_proposal(config, name, "cuisine", today=TODAY, correction=correction) == {
        "status": "refused", "reason": "changed"}
    assert validate.keep_proposal(config, name, "cuisine", today=TODAY, correction=fix(config, name, version="0" * 64))[
        "reason"] == "changed"
    assert (inbox(config) / name).exists() and not (config.vault_path / "cuisine" / "Levain d'hiver.md").exists()


@pytest.mark.parametrize("correction", ["texte", ["a"], {"title": "x", "body": "y"}])
def test_correction_mal_formee(config: Config, correction) -> None:
    """V10 : une correction qui n'est pas {title, body, version} est refusée."""
    name = propose(config)
    result = validate.keep_proposal(config, name, "cuisine", today=TODAY, correction=correction)
    assert result["status"] == "refused" and result["reason"] in {"invalid", "changed"}
    assert (inbox(config) / name).exists()


def test_correction_trop_longue(config: Config) -> None:
    """V10 : la note corrigée ne dépasse jamais 100 000 octets."""
    name = propose(config)
    for body in ("é" * 60_000, "x" * 100_001, "\ud800"):
        result = validate.keep_proposal(config, name, "cuisine", today=TODAY, correction=fix(config, name, body=body))
        assert result == {"status": "refused", "reason": "too_long"}
    assert (inbox(config) / name).exists()


# --- V11, V12 : alerte secrets ----------------------------------------------------------------------


def test_liste_signale_les_secrets(config: Config) -> None:
    """V11 : la liste de la boîte donne, pour chaque proposition, ce qui ressemble à un secret (sans le recopier)."""
    name = propose(config, body="Wifi\nmot de passe : Hunter2!")
    item = opened(config, name)
    assert item["sensitive"] == [{"kind": "password", "field": "body", "line": 4}]  # « # titre » et ligne vide avant
    assert "Hunter2" not in str(item["sensitive"])
    assert len(item["version"]) == 64
    assert opened(config, propose(config, title="Autre"))["sensitive"] == []


def test_garder_avec_secret_demande_confirmation(config: Config) -> None:
    """V12 : « Garder » prévient d'abord ; « Garder quand même » écrit la note."""
    name = propose(config, body="clé API = sk-ant-api03-abcdefghijklmnopqrstuv")
    before = sorted(p.as_posix() for p in config.vault_path.rglob("*"))
    result = validate.keep_proposal(config, name, "cuisine", today=TODAY)
    assert result == {"status": "sensitive", "found": [{"kind": "api_key", "field": "body", "line": 3}]}
    assert sorted(p.as_posix() for p in config.vault_path.rglob("*")) == before
    assert validate.keep_proposal(config, name, "cuisine", today=TODAY, confirmed=True)["status"] == "kept"


def test_correction_retire_le_secret(config: Config) -> None:
    """V12 : l'alerte relit le texte corrigé : secret retiré, plus de question."""
    name = propose(config, body="mot de passe : Hunter2!")
    correction = fix(config, name, body="Mot de passe rangé dans le gestionnaire.")
    assert validate.keep_proposal(config, name, "cuisine", today=TODAY, correction=correction)["status"] == "kept"


def test_secret_ajoute_par_la_correction(config: Config) -> None:
    """V12 : un secret ajouté pendant la correction est signalé aussi."""
    name = propose(config)
    correction = fix(config, name, title="Solde", body="Solde du portefeuille : 0,5 BTC")
    assert validate.keep_proposal(config, name, "cuisine", today=TODAY, correction=correction) == {
        "status": "sensitive", "found": [{"kind": "amount", "field": "body", "line": 1}]}


def test_alerte_avant_nouveau_domaine(config: Config) -> None:
    """V2, V12 : l'alerte vient avant la question « Le créer ? », et la confirmation est gardée ensuite."""
    name = propose(config, domain="jardin", body="pin: 1234")
    assert validate.keep_proposal(config, name, "jardin", today=TODAY)["status"] == "sensitive"
    assert validate.keep_proposal(config, name, "jardin", today=TODAY, confirmed=True) == {
        "status": "new_domain", "domain": "jardin"}
    assert validate.keep_proposal(config, name, "jardin", True, today=TODAY, confirmed=True)["status"] == "kept"


def test_confirmation_stricte(config: Config) -> None:
    """V12 : seul True vaut confirmation."""
    name = propose(config, body="pin: 1234")
    for value in ("true", 1, "oui"):
        assert validate.keep_proposal(config, name, "cuisine", today=TODAY, confirmed=value)["status"] == "sensitive"


def test_page_correction_et_alerte() -> None:
    """V9, V11, V12 : la page envoie la correction avec « Garder », montre l'alerte et demande « Garder quand même »."""
    assert 'var fix = el("button", "fix", texts.inbox_edit);' in INBOX_JS
    assert "var correction = dirty() ? { title: editing.title.value, body: editing.body.value, version: item.version } : null;" in INBOX_JS
    assert 'status === "sensitive"' in INBOX_JS and "send(newDomain, true)" in INBOX_JS
    assert "texts.inbox_sensitive.replace" in INBOX_JS
    assert "if (!value && dirty()) { leave(function () { open(false); }); return; }" in INBOX_JS
    assert "title.value = item.title;" in INBOX_JS and "body.value = item.body;" in INBOX_JS  # E7 : propriétés
