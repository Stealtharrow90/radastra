"""Bulles « c'est quoi ? » de la fenêtre (section 22, E48)."""

import re

import pytest

from radastra.i18n import set_language, t
from radastra.ui import app, graph

WEB = app.WEB_DIR
KEYS = ("domain", "age", "twinkle", "links", "type", "author", "tokens")


@pytest.fixture(autouse=True)
def french():
    set_language("fr")


def read(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("language", ["fr", "en"])
def test_textes_des_bulles(language: str) -> None:
    """E48 : chaque bulle a son texte dans les deux langues, envoyé par get_graph()."""
    set_language(language)
    for key in ("what", *KEYS):
        assert f"help_{key}" in graph.TEXT_KEYS
        text = t(f"ui.help_{key}")
        assert text != f"ui.help_{key}" and "<" not in text.replace("[[", ""), key


def test_sept_bulles_placees() -> None:
    """E48 : légende (3), Réglages (2), lecture d'une note (1), « Lu par Claude » (1)."""
    galaxy, reader, reads = read("galaxy.js"), read("reader.js"), read("reads.js")
    assert 'help(head, "domain");' in galaxy
    assert 'help(ramp, "age");' in galaxy
    assert 'help(claudeNote, "twinkle");' in galaxy
    assert 'helpOnce("links-shown", "links");' in galaxy and 'helpOnce("shapes", "type");' in galaxy
    assert 'window.RadastraHelp.attach(line, "author");' in reader
    assert 'window.RadastraHelp.attach(totalLine, "tokens");' in reads
    placed = set(re.findall(r'"(\w+)"\);', galaxy + reader + reads)) & set(KEYS)
    assert placed == set(KEYS)


def test_pas_de_bulle_pour_les_tags() -> None:
    """E48 : la fenêtre ne montre pas les tags, donc pas de bulle pour eux."""
    assert "help_tag" not in graph.TEXT_KEYS and "help_tags" not in graph.TEXT_KEYS


def test_bulle_en_texte_et_accessible() -> None:
    """E48 : texte mis comme texte, rôle tooltip, aria-describedby, bouton qui ne soumet rien."""
    js = read("help.js")
    assert "bubble.textContent = text;" in js and "innerHTML" not in js
    assert 'bubble.setAttribute("role", "tooltip");' in js
    assert 'button.setAttribute("aria-describedby", id);' in js
    assert 'button.type = "button";' in js
    assert 'button.setAttribute("aria-label", texts.help_what || "?");' in js


def test_une_seule_bulle_et_fermeture() -> None:
    """E48 : ouvrir une bulle ferme l'autre ; Échap ferme la bulle avant le panneau ; clic ailleurs."""
    js = read("help.js")
    assert "if (openButton !== button) hide();" in js
    assert 'event.key === "Escape" && openButton !== null' in js
    assert "event.stopPropagation(); // Échap ferme d'abord la bulle" in js
    assert "}, true);" in js  # écouteur en capture : passe avant ceux des panneaux
    assert 'document.addEventListener("click", function (event) {' in js


def test_clic_sur_le_point_d_interrogation_neutre() -> None:
    """E48 : dans un <label> ou un bouton, le clic sur « ? » ne coche ni ne centre rien."""
    js = read("help.js")
    body = js[js.index('button.addEventListener("click"') :]
    assert body.index("event.preventDefault();") < body.index("show(button);")
    assert "event.stopPropagation();" in body


def test_pages_chargent_les_bulles() -> None:
    """E48 : help.js chargé dans les deux pages avant les panneaux ; style présent ; légende repliée sans « ? »."""
    for page in ("index.html", "demo.html"):
        html = read(page)
        assert html.index('src="help.js"') < html.index('src="inbox.js"')
    css = read("style.css")
    assert ".whatis-bubble { position: fixed;" in css and ".legend.folded button.whatis { display: none; }" in css
    assert "if (window.RadastraHelp) window.RadastraHelp.init(texts);" in read("galaxy.js")
