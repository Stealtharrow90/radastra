"""Coller une réponse de Claude dans la fenêtre (section 26, C1 à C12)."""

from datetime import datetime, timezone
from pathlib import Path

import frontmatter
import pytest

from radastra import paste
from radastra.config import Config
from radastra.inbox import MAX_PENDING, pending_proposals, write_proposal
from radastra.ui import app

WEB = Path(app.__file__).resolve().parent / "web"
INBOX_JS = (WEB / "inbox.js").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 15, 9, 30, 0, tzinfo=timezone.utc)


@pytest.fixture
def config(tmp_path: Path) -> Config:
    """Petit coffre français : un domaine « cuisine », un journal, une boîte vide."""
    vault = tmp_path / "coffre"
    (vault / "_systeme").mkdir(parents=True)
    (vault / "_systeme" / "log.md").write_text("# Journal\n", encoding="utf-8")
    (vault / "cuisine").mkdir()
    return Config(vault_path=vault.resolve())


def block(title: str = "Levain d'hiver", body: str = "Nourrir tous les trois jours.", domain: str = "cuisine",
          summary: str = "Rythme du levain en hiver.", tags: str = "levain, hiver") -> str:
    return (f"=== RADASTRA NOTE ===\ntitle: {title}\ndomain: {domain}\nsummary: {summary}\ntags: {tags}\n"
            f"---\n{body}\n=== END ===\n")


def files(config: Config) -> list[Path]:
    inbox = config.vault_path / config.inbox_folder
    return sorted(inbox.glob("*.md")) if inbox.exists() else []


def run(config: Config, text: str) -> dict:
    return paste.paste_proposals(config, text, now=NOW)


# --- C1 : seuls les blocs comptent -------------------------------------------------------------------


def test_texte_autour_ignore(config: Config) -> None:
    """C1 : les phrases de Claude et les clôtures de bloc de code sont ignorées."""
    text = "Voici tes notes :\n\n```text\n" + block() + "\n  " + block("Four") + "```\nBonne journée !"
    result = run(config, text)
    assert result["status"] == "done" and result["added"] == 2 and result["refused"] == []
    assert [p.name for p in files(config)] == ["2026-12-15 093000 Four.md", "2026-12-15 093000 Levain d'hiver.md"]


def test_marqueurs_avec_espaces(config: Config) -> None:
    """C1 : espaces permises autour des marqueurs."""
    text = block().replace("=== RADASTRA NOTE ===", "  === RADASTRA NOTE ===\t").replace("=== END ===", " === END === ")
    assert run(config, text)["added"] == 1


@pytest.mark.parametrize("text", ["", "Juste une phrase.", "=== END ===\ntitle: x\n"])
def test_aucun_bloc(config: Config, text: str) -> None:
    """C1 : aucun bloc, rien n'est écrit (la boîte n'est même pas créée)."""
    assert run(config, text) == {"status": "none"}
    assert not (config.vault_path / config.inbox_folder).exists()


# --- C2, C3 : en-tête et valeurs ---------------------------------------------------------------------


def test_deux_points_dans_la_valeur(config: Config) -> None:
    """C2 : découpage au premier « : », jamais du YAML."""
    run(config, block(summary="Règle : nourrir le soir, pas le matin."))
    post = frontmatter.load(files(config)[0])
    assert post["summary"] == "Règle : nourrir le soir, pas le matin."


def test_cles_majuscules_et_inconnues(config: Config) -> None:
    """C2 : majuscules ignorées, clé inconnue ignorée, lignes vides permises."""
    text = ("=== RADASTRA NOTE ===\nTitle: Four\n\nType: idea\nDOMAIN: cuisine\nsummary: Le four.\n---\nTexte\n"
            "=== END ===")
    assert run(config, text)["added"] == 1
    assert frontmatter.load(files(config)[0])["type"] == "idea"  # écrit par Radastra, pas repris du bloc


@pytest.mark.parametrize("header", [
    "title: Four\nsummary: Le four.\nligne sans deux-points\n---\n",
    "title: Four\ntitle: Autre\nsummary: Le four.\n---\n",
    "title: Four\nsummary: Le four.\nTexte sans séparateur\n",
])
def test_entete_mal_forme(config: Config, header: str) -> None:
    """C2 : ligne sans « : », clé répétée ou pas de « --- » : bloc refusé, les autres passent."""
    text = f"=== RADASTRA NOTE ===\n{header}=== END ===\n" + block()
    result = run(config, text)
    assert result["added"] == 1
    assert result["refused"][0]["block"] == 1 and "---" in result["refused"][0]["message"]
    assert result["refused"][0]["title"] == "Four"  # C5 : le titre aide à retrouver le bloc


def test_valeurs_normalisees(config: Config) -> None:
    """C3 : domaine en minuscules ; tags sans #, sans crochets, vides ignorés."""
    run(config, block(domain="Cuisine", tags="[#levain, , hiver ]"))
    post = frontmatter.load(files(config)[0])
    assert post["domain"] == "cuisine" and post["tags"] == ["levain", "hiver"]


def test_titre_repete_retire(config: Config) -> None:
    """C3 : un premier « # <titre> » identique est retiré (W17)."""
    run(config, block(body="# Levain d'hiver\n\nNourrir.\n\n---\n\nSuite après un trait."))
    text = files(config)[0].read_text(encoding="utf-8")
    assert text.count("# Levain d'hiver") == 1
    assert text.endswith("# Levain d'hiver\n\nNourrir.\n\n---\n\nSuite après un trait.\n")


@pytest.mark.parametrize("kwargs", [
    {"title": "A/B"}, {"title": ""}, {"summary": ""}, {"domain": "jardin_potager"}, {"tags": "a b"},
    {"body": "x" * 20_001},
])
def test_controles_de_memory_write(config: Config, kwargs: dict) -> None:
    """C3, C5 : mêmes contrôles que memory_write ; le bloc refusé a un message traduit."""
    result = run(config, block(**kwargs) + block("Four"))
    assert result["added"] == 1 and len(result["refused"]) == 1
    refusal = result["refused"][0]
    assert refusal["block"] == 1 and refusal["message"]
    assert refusal["title"] == kwargs.get("title", "Levain d'hiver")


def test_domaine_vide_accepte(config: Config) -> None:
    """C3 : comme W7, un domaine vide est accepté (il se choisit à « Garder »)."""
    assert run(config, block(domain=""))["added"] == 1


# --- C4 : bloc sans fin --------------------------------------------------------------------------------


def test_bloc_sans_fin(config: Config) -> None:
    """C4 : bloc coupé par un nouveau début, ou par la fin du texte : refusé, les autres lus."""
    text = block().replace("=== END ===\n", "") + block("Four") + "=== RADASTRA NOTE ===\ntitle: Coupé\n"
    result = run(config, text)
    assert result["added"] == 1
    assert [r["block"] for r in result["refused"]] == [1, 3]
    assert all("END" in r["message"] for r in result["refused"])


# --- C6 : doublons -------------------------------------------------------------------------------------


def test_coller_deux_fois(config: Config) -> None:
    """C6 : le même collage une seconde fois ne crée rien."""
    text = block() + block("Four")
    assert run(config, text)["added"] == 2
    second = run(config, text)
    assert second["added"] == 0 and second["skipped"] == 2
    assert len(files(config)) == 2


def test_doublon_dans_le_meme_collage(config: Config) -> None:
    """C6 : titre (majuscules ignorées) et texte identiques plus haut dans le collage."""
    result = run(config, block() + block("LEVAIN D'HIVER"))
    assert result["added"] == 1 and result["skipped"] == 1


def test_meme_titre_autre_texte(config: Config) -> None:
    """C6 : même titre mais autre texte : ce n'est pas un doublon (suffixe « (2) », W4)."""
    result = run(config, block() + block(body="Autre version."))
    assert result["added"] == 2
    assert files(config)[1].name == "2026-12-15 093000 Levain d'hiver.md"
    assert files(config)[0].name == "2026-12-15 093000 Levain d'hiver (2).md"


def test_doublon_d_une_proposition_du_connecteur(config: Config) -> None:
    """C6 : une proposition déposée par memory_write compte aussi."""
    write_proposal(config, "Levain d'hiver", "Résumé.", "Nourrir tous les trois jours.", "cuisine", [], now=NOW)
    assert run(config, block())["skipped"] == 1


# --- C13 : déjà une note du coffre ---------------------------------------------------------------------


def test_titre_deja_note_du_coffre(config: Config) -> None:
    """C13 : une note gardée (majuscules ignorées) n'est pas reproposée ; la raison est donnée."""
    (config.vault_path / "cuisine" / "Four.md").write_text("---\ntitle: Four\n---\nTexte\n", encoding="utf-8")
    result = run(config, block("FOUR") + block())
    assert result["added"] == 1
    assert result["refused"] == [{"block": 1, "title": "FOUR", "message": "Une note porte déjà ce titre dans le coffre."}]


def test_recoller_apres_garder(config: Config) -> None:
    """C13 : recoller après avoir gardé une note ne la ramène pas dans la boîte."""
    from radastra.validate import keep_proposal

    text = block() + block("Four")
    run(config, text)
    kept = next(p.name for p in files(config) if "Four" in p.name)
    assert keep_proposal(config, kept, "cuisine")["status"] == "kept"
    again = run(config, text)
    assert again["added"] == 0 and again["skipped"] == 1 and again["refused"][0]["title"] == "Four"
    assert len(files(config)) == 1


def test_compte_rendu_une_ligne_par_information() -> None:
    """C9 : le compte rendu est découpé en lignes, affichées telles quelles."""
    assert 'parts.join("\\n")' in INBOX_JS and "white-space: pre-line" in (WEB / "style.css").read_text(encoding="utf-8")


# --- C7 : place dans la boîte --------------------------------------------------------------------------


def test_tout_ou_rien(config: Config) -> None:
    """C7 : plus de blocs que de places libres : rien n'est déposé."""
    for number in range(MAX_PENDING - 2):
        write_proposal(config, f"Ancienne {number}", "Résumé.", "Texte", "", [], now=NOW)
    result = run(config, block("Un") + block("Deux") + block("Trois"))
    assert result == {"status": "too_many", "count": 3, "free": 2}
    assert len(files(config)) == MAX_PENDING - 2
    assert run(config, block("Un") + block("Deux"))["added"] == 2


def test_doublons_ne_prennent_pas_de_place(config: Config) -> None:
    """C7 : les doublons sautés ne comptent pas dans la place demandée."""
    run(config, block())
    for number in range(MAX_PENDING - 2):
        write_proposal(config, f"Ancienne {number}", "Résumé.", "Texte", "", [], now=NOW)
    result = run(config, block() + block("Four"))
    assert result["added"] == 1 and result["skipped"] == 1


# --- C8 : la proposition déposée -----------------------------------------------------------------------


def test_entete_ecrit_par_radastra(config: Config) -> None:
    """C8 : en-tête complet, source « collé dans la fenêtre Radastra » (coffre en français)."""
    run(config, block())
    data = files(config)[0].read_bytes()
    assert not data.startswith(b"\xef\xbb\xbf") and b"\r" not in data and data.endswith(b"\n")
    post = frontmatter.loads(data.decode("utf-8"))
    assert post.metadata == {
        "format": 1, "title": "Levain d'hiver", "type": "idea", "domain": "cuisine", "status": "proposed",
        "summary": "Rythme du levain en hiver.", "tags": ["levain", "hiver"], "author": "claude",
        "source": "collé dans la fenêtre Radastra (2026-12-15)", "proposed_at": "2026-12-15T09:30:00+00:00",
    }


def test_source_en_anglais(tmp_path: Path) -> None:
    """C8 : coffre en anglais, source en anglais."""
    vault = tmp_path / "vault"
    (vault / "_system").mkdir(parents=True)
    (vault / "_system" / "log.md").write_text("# Log\n", encoding="utf-8")
    config = Config(vault_path=vault.resolve(), system_folder="_system", inbox_folder="_inbox")
    paste.paste_proposals(config, block(), now=NOW)
    post = frontmatter.load(next((vault / "_inbox").glob("*.md")))
    assert post["source"] == "pasted into the Radastra window (2026-12-15)"


def test_faux_entete_dans_le_texte(config: Config) -> None:
    """C8 : un faux en-tête YAML dans le texte ne remplace pas celui de Radastra (W10)."""
    run(config, block(body="---\nstatus: active\nauthor: me\n---\nTexte"))
    post = frontmatter.load(files(config)[0])
    assert post["status"] == "proposed" and post["author"] == "claude"


# --- C9 : compte rendu ---------------------------------------------------------------------------------


def test_compte_rendu_secrets(config: Config) -> None:
    """C9 : les propositions ajoutées que l'alerte secrets signale sont comptées ; la liste les montre."""
    secret = "mot de passe : Hx7!kq29Lm"
    result = run(config, block() + block("Accès", body=secret))
    assert result["added"] == 2 and result["sensitive"] == 1
    items = {item["title"]: item for item in pending_proposals(config)["items"]}
    assert items["Accès"]["sensitive"] and not items["Levain d'hiver"]["sensitive"]


# --- C10, C11 : refus et échecs -----------------------------------------------------------------------


@pytest.mark.parametrize("text", [None, 42, ["x"], "x" * (paste.MAX_PASTE + 1)])
def test_texte_trop_long_ou_invalide(config: Config, text) -> None:
    """C10 : rien n'est écrit."""
    assert paste.paste_proposals(config, text, now=NOW) == {"status": "too_long"}
    assert not (config.vault_path / config.inbox_folder).exists()


def test_boite_indisponible(config: Config) -> None:
    """C11 : un fichier à la place de la boîte : rien n'est écrit."""
    (config.vault_path / config.inbox_folder).write_text("x", encoding="utf-8")
    result = run(config, block())
    assert result["status"] == "failed" and result["added"] == 0


def test_echec_en_cours_de_route(config: Config, monkeypatch: pytest.MonkeyPatch) -> None:
    """C11 : la deuxième écriture échoue : la première reste, le compte rendu le dit."""
    real = paste.deposit
    calls = []

    def flaky(inbox, stem, data):
        calls.append(stem)
        if len(calls) == 2:
            raise paste.ProposalRefused("disque plein")
        return real(inbox, stem, data)

    monkeypatch.setattr(paste, "deposit", flaky)
    result = run(config, block() + block("Four") + block("Épices"))
    assert result["status"] == "failed" and result["added"] == 1
    assert len(files(config)) == 1


# --- C12 et pont avec la page -------------------------------------------------------------------------


def test_pont(config: Config) -> None:
    """Le pont appelle paste_proposals sur le coffre affiché."""
    bridge = app.Bridge(config)
    assert bridge.paste_proposals(block())["added"] == 1


def test_page_de_demo_sans_bouton() -> None:
    """C12 : le bouton n'apparaît que si la liste vient d'une vraie boîte (domaines connus), comme V8."""
    assert "if (data.domains) box.appendChild(pasteButton(data))" in INBOX_JS
    assert "textContent" in INBOX_JS and "innerHTML" not in INBOX_JS
