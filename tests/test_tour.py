"""Visite guidée (E49 à E51) : étapes, mouvements doux, dernière étape."""

import json
import re
from pathlib import Path

import pytest

from radastra.config import Config
from radastra.i18n import LOCALES_DIR
from radastra.ui import app
from radastra.ui.graph import TEXT_KEYS

WEB = app.WEB_DIR
TOUR = (WEB / "tour.js").read_text(encoding="utf-8")
GALAXY = (WEB / "galaxy.js").read_text(encoding="utf-8")
STEPS = ["welcome", "domains", "age", "links", "read", "vault_example", "vault_real", "twinkle", "reads", "inbox", "settings"]


# --- E49 : les étapes ------------------------------------------------------------------------------


def test_six_etapes_dans_l_ordre() -> None:
    """E49 : six étapes, la dernière selon le coffre (exemple ou vrai)."""
    keys = re.findall(r'\{ key: "(\w+)"', TOUR)
    assert keys == ["welcome", "domains", "age", "links", "read", "twinkle", "reads", "inbox", "settings"]
    assert "var ESSENTIAL = 6;" in TOUR
    assert 'key: example ? "vault_example" : "vault_real"' in TOUR
    assert 'anchor: "#legend", enter' in TOUR and '"#note"' in TOUR
    # Étape de l'âge : bulle sous la légende, pour laisser libre le centre où la caméra pose l'étoile.
    assert '{ key: "age", anchor: "#legend", below: true' in TOUR


@pytest.mark.parametrize("language", ["fr", "en"])
def test_textes_de_la_visite(language: str) -> None:
    """E49 : chaque étape a un titre et un texte, dans les deux langues, transmis à la page."""
    texts = json.loads((LOCALES_DIR / f"{language}.json").read_text(encoding="utf-8"))
    names = [f"tour_{s}" for s in STEPS] + [f"tour_{s}_title" for s in STEPS]
    names += ["tour_links_none", "tour_twinkle_none", "tour_twinkle_off", "tour_age_none_title", "tour_age_none", "tour_next", "tour_prev", "tour_skip", "tour_done", "tour_step", "tour_open_folder", "tour_folder_failed",
              "tour_more", "tour_more_step", "tour_again"]
    for name in names:
        assert texts.get(f"ui.{name}"), name
        assert name in TEXT_KEYS, name
    assert texts["ui.tour_step"] == "{{n}} / {{total}}"
    assert texts["ui.tour_more_step"].endswith("{{n}} / {{total}}")


def test_jamais_un_hub_comme_exemple() -> None:
    """E49 : les étoiles montrées ne sont jamais un hub, le journal ni le dossier système."""
    assert 'n.type !== "hub" && n.type !== "log" && String(n.domain).charAt(0) !== "_"' in GALAXY


def test_clavier() -> None:
    """E49 : → ← Échap, écoutés avant les autres, jamais pendant une saisie ; Échap ne ferme rien d'autre."""
    assert 'document.addEventListener("keydown", onKey, true)' in TOUR
    assert "/^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName) || target.isContentEditable" in TOUR
    for key in ('"ArrowRight"', '"ArrowLeft"', '"Escape"'):
        assert key in TOUR
    assert "event.stopPropagation();" in TOUR


def test_demarrage_une_seule_fois_sur_l_exemple() -> None:
    """E49 : démarrage seul seulement sur le coffre d'exemple, jamais vu, après la vue d'ensemble."""
    assert "if (!session || !session.example || seen() || isOpen()) return;" in TOUR
    assert "remember();\n    start();" in TOUR
    # Après le vol d'ouverture (ou tout de suite s'il est décoché) : la vue d'ensemble est posée.
    assert "window.setTimeout(window.RadastraTour.ready, arrival + 800)" in GALAXY
    assert "window.RadastraTour.init(texts, data.session)" in GALAXY


def test_bulle_accessible() -> None:
    """E49 : la bulle est une boîte de dialogue nommée par son titre ; le focus va sur « Suivant »."""
    for page in ("index.html", "demo.html"):
        html = (WEB / page).read_text(encoding="utf-8")
        assert '<div id="tour" class="tour" role="dialog" aria-labelledby="tour-title" hidden></div>' in html
    assert 'title.id = "tour-title";' in TOUR and "forward.focus();" in TOUR


# --- E50 : mouvements doux -------------------------------------------------------------------------


def test_aucun_vol_en_mode_calme() -> None:
    """E50 : vols de 1,8 s, aucun en mode calme ni si le système réduit les animations."""
    assert "var TOUR_FLIGHT_MS = 1800;" in GALAXY
    assert "function tourFlight() { return calm || reduceMotion ? 0 : TOUR_FLIGHT_MS; }" in GALAXY
    # Chaque geste de la visite passe par tourFlight() : aucun vol à la durée normale.
    gestures = GALAXY[GALAXY.index("var tour = {"):GALAXY.index("slowComets:")]
    assert gestures.count("tourFlight()") == 3 and "flight(FLIGHT_MS)" not in gestures


def test_galaxie_immobile_pendant_la_visite() -> None:
    """E50 : la rotation s'arrête pendant la visite et reprend après."""
    assert "if (graph && !calm && !flying && !touring) {" in GALAXY
    assert "galaxy().hold(true);" in TOUR and "if (g) g.hold(false);" in TOUR


def test_cometes_ralenties_aux_liens() -> None:
    """E50 : comètes 3 fois moins vite à l'étape des liens, vitesse rendue en la quittant."""
    assert "cometBrake = value ? 0.35 : 1;" in GALAXY
    assert "cometPace * cometBrake *" in GALAXY
    assert "g.slowComets(true);" in TOUR and "leave: function (g) { g.slowComets(false); }" in TOUR
    # Quitter la visite en pleine étape des liens rend aussi la vitesse.
    close = TOUR[TOUR.index("function close()"):TOUR.index("function isOpen()")]
    assert "steps[index].leave" in close


# --- E51 : dernière étape --------------------------------------------------------------------------


def test_ouvrir_le_dossier_de_radastra(tmp_path: Path, monkeypatch) -> None:
    """E51 : ouvre le dossier de Radastra, créé s'il manque ; jamais un chemin venu de la page."""
    opened = []
    monkeypatch.setattr(app, "open_in_file_manager", opened.append)
    home = tmp_path / "Radastra"
    bridge = app.Bridge(Config(vault_path=tmp_path.resolve(), ui_storage=home / "fenetre"))
    assert bridge.open_config_folder() == {"ok": True}
    assert opened == [home] and home.is_dir()


def test_ouvrir_le_dossier_echec(tmp_path: Path, monkeypatch) -> None:
    """E51 : explorateur introuvable ou dossier inconnu : réponse « non », jamais d'erreur."""
    def broken(folder):
        raise OSError("pas d'explorateur")

    monkeypatch.setattr(app, "open_in_file_manager", broken)
    bridge = app.Bridge(Config(vault_path=tmp_path.resolve(), ui_storage=tmp_path / "fenetre"))
    assert bridge.open_config_folder() == {"ok": False}
    assert app.Bridge(Config(vault_path=tmp_path.resolve())).open_config_folder() == {"ok": False}


def test_bouton_seulement_sur_l_exemple() -> None:
    """E51 : le bouton du dossier n'apparaît qu'à la dernière étape du coffre d'exemple."""
    assert "folder: example" in TOUR
    assert "window.RadastraBridge.openConfigFolder()" in TOUR


# --- E52 : étapes en option -----------------------------------------------------------------------


def test_etapes_en_option() -> None:
    """E52 : après la 6e étape, « En savoir plus » mène aux quatre options ; sinon « Terminer »."""
    assert 'bar.appendChild(button(texts.tour_more, "more", function () { show(index + 1); }));' in TOUR
    assert 'forward = button(texts.tour_done, "next", close);' in TOUR
    # Compteur : « n / 6 » pour l'essentiel, « En savoir plus : n / 4 » ensuite.
    assert ".replace(\"{n}\", index - ESSENTIAL + 1).replace(\"{total}\", steps.length - ESSENTIAL)" in TOUR
    assert '.replace("{n}", index + 1).replace("{total}", ESSENTIAL)' in TOUR


def test_options_ouvrent_puis_ferment_leur_panneau() -> None:
    """E52 : chaque option ouvre son panneau par son bouton, et le referme en partant."""
    for name in ("reads", "inbox", "settings"):
        assert f'openPanel("{name}"); }}' in TOUR
        assert f'leave: function () {{ closePanel("{name}"); }}' in TOUR
        assert f'anchor: "#{name}"' in TOUR
    # Un panneau absent (bouton caché : lectures désactivées) n'est jamais forcé.
    assert "if (toggle && !toggle.hidden && !panelOpen(name)) toggle.click();" in TOUR


def test_note_de_claude_montree() -> None:
    """E52 : l'étape du scintillement vise la note de Claude la plus reliée, sinon la vue d'ensemble."""
    assert 'notes.filter(function (n) { return n.author === "claude"; })' in GALAXY
    assert "if (targets.claude) g.look(targets.claude); else g.overview();" in TOUR


# --- E53 : revoir la visite -------------------------------------------------------------------------


def test_revoir_la_visite() -> None:
    """E53 : bouton dans les Réglages de la fenêtre (pas de la démo), qui relance depuis le début."""
    for page in ("index.html", "demo.html"):
        html = (WEB / page).read_text(encoding="utf-8")
        assert '<button id="tour-again" type="button" hidden></button>' in html
    assert "if (again && session) {" in TOUR
    assert 'again.addEventListener("click", start);' in TOUR
    start = TOUR[TOUR.index("function start()"):TOUR.index("function close()")]
    assert "closePanels();" in start and "show(0);" in start


# --- E54 : visite sur un vrai coffre ---------------------------------------------------------------


def test_phrase_simple_quand_un_exemple_manque() -> None:
    """E54 : sans lien ou sans note de Claude, la bulle prend la phrase « _none » au lieu d'un vide."""
    assert 'key: "links", variant: targets.linked ? "" : "none"' in TOUR
    assert 'variant: !targets.claude ? "none"' in TOUR
    assert 'texts["tour_" + step.key + suffix]' in TOUR
    # Sans exemple, la caméra revient à la vue d'ensemble au lieu de viser une étoile absente.
    assert "if (targets.linked) g.look(targets.linked); else g.overview();" in TOUR


def test_toujours_une_note_a_ouvrir() -> None:
    """E54 : « Lire une note » ouvre la plus reliée, sinon la plus ancienne."""
    assert "var note = targets.linked || targets.oldest;" in TOUR


@pytest.mark.parametrize("language, name, words", [
    ("fr", "Premiers pas.md", "Seule la fenêtre de Radastra peut changer une note"),
    ("en", "Getting started.md", "Only the Radastra window can change a note"),
])
def test_premiers_pas_a_jour(language: str, name: str, words: str) -> None:
    """E43, E54 : le coffre de départ ne dit plus que Radastra ne modifie jamais les notes."""
    root = Path(app.__file__).resolve().parents[1] / "starter_vault" / language / "explorations" / name
    text = root.read_text(encoding="utf-8")
    assert words in text
    assert "Radastra ne modifie jamais vos notes" not in text and "Radastra never modifies your notes" not in text


# --- E55 : la visite suit les réglages de la personne ----------------------------------------------


def test_age_selon_le_theme() -> None:
    """E55 : hors thème réaliste, l'étape de l'âge prend sa variante « none », avec son propre titre."""
    assert 'ageColors: function () { return theme === "realistic"; }' in GALAXY
    assert 'key: "age", anchor: "#legend", below: true, variant: ageColors ? "" : "none"' in TOUR
    assert 'texts["tour_" + step.key + suffix + "_title"] || texts["tour_" + step.key + "_title"]' in TOUR


def test_scintillement_coupe() -> None:
    """E55 : scintillement coupé dans les Réglages, l'étape des notes de Claude prend la variante « off »."""
    assert "twinkles: function () { return twinkle; }" in GALAXY
    assert 'variant: !targets.claude ? "none" : (twinkles ? "" : "off")' in TOUR


@pytest.mark.parametrize("language, words", [("fr", "Réaliste"), ("en", "Realistic")])
def test_variantes_nomment_les_reglages(language: str, words: str) -> None:
    """E55 : les phrases citent les vrais noms des réglages, tels que la fenêtre les affiche."""
    data = json.loads((LOCALES_DIR / f"{language}.json").read_text(encoding="utf-8"))
    assert data["ui.theme_realistic"] in data["ui.tour_age_none"] and words == data["ui.theme_realistic"]
    assert data["ui.twinkle"] in data["ui.tour_twinkle_off"]
