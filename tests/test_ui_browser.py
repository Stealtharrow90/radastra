"""Tests de bout en bout de la fenêtre, dans un vrai navigateur (section 22).

La page de démonstration (`demo.html`, coffre d'exemple de `demo-data.js`) charge le
vrai code de la fenêtre (galaxy.js, reader.js, inbox.js, reads.js, tour.js…). Ces tests
la pilotent avec Playwright et Edge, par de vrais gestes de souris et de clavier : ils
attrapent ce qu'un utilisateur verrait en cliquant (écran noir, panneau qui ne s'ouvre
pas, erreur JavaScript), ce que les tests qui lisent le texte des .js ne voient pas.

`window.RADASTRA_DEBUG` (démo seulement) sert à LIRE l'état (caméra, étoile choisie) et
à trouver où une étoile est dessinée à l'écran ; les actions passent toujours par la
souris ou le clavier.

Sans Playwright ou sans Edge (autre machine, GitHub), les tests sont sautés.
"""

from __future__ import annotations

import functools
import json
import math
import os
import threading
import time
from collections.abc import Iterator
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

WEB_DIR = Path(__file__).resolve().parents[1] / "src" / "radastra" / "ui" / "web"
VIEWPORT = {"width": 1280, "height": 800}
# Sur GitHub (CI=true), la galaxie est dessinée sans carte graphique : tout est plus lent.
SLOW = 3 if os.environ.get("CI") else 1
FLIGHT_WAIT_MS = 6000 * SLOW  # un vol de caméra dure 1,2 s (FLIGHT_MS) ; marge pour un PC lent
# Avertissement connu, sans conséquence : 3d-force-graph embarque sa propre copie de Three.js.
IGNORED_CONSOLE = ("Multiple instances of Three.js",)


# --- Serveur et navigateur -------------------------------------------------------------------


class _QuietHandler(SimpleHTTPRequestHandler):
    """Sert le dossier de la page sans écrire chaque requête dans la console."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - signature imposée
        pass


@pytest.fixture(scope="module")
def server() -> Iterator[str]:
    """Petit serveur HTTP local (une adresse file:// ne charge pas les scripts)."""
    handler = functools.partial(_QuietHandler, directory=str(WEB_DIR))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.fixture  # un navigateur neuf par test : sans carte graphique, il ralentit au fil des pages
def browser() -> Iterator[Any]:
    """Edge sans fenêtre ; test sauté s'il ne démarre pas (navigateur absent).

    Sur GitHub (RADASTRA_REQUIRE_BROWSER=1, machine Windows), un navigateur absent est
    une erreur : sinon les tests au clic seraient sautés sans que personne le voie.
    """
    stop = pytest.fail if os.environ.get("RADASTRA_REQUIRE_BROWSER") else pytest.skip
    try:
        manager = sync_api.sync_playwright().start()
    except Exception as error:  # pilote de Playwright absent ou cassé
        stop(f"Playwright indisponible : {error}")
    try:
        try:
            instance = manager.chromium.launch(channel="msedge", headless=True)
        except Exception as error:
            stop(f"Edge indisponible : {error}")
        yield instance
        instance.close()
    finally:
        manager.stop()


class Galaxy:
    """Une page de démonstration ouverte, avec les erreurs JavaScript relevées."""

    def __init__(self, page: Any) -> None:
        self.page = page
        self.errors: list[str] = []
        page.on("pageerror", lambda error: self.errors.append(f"pageerror : {error}"))
        page.on("console", self._console)
        page.on("response", self._response)

    def _response(self, response: Any) -> None:
        # L'icône d'onglet n'existe pas dans la page : le navigateur la demande quand même.
        if response.status >= 400 and not response.url.endswith("/favicon.ico"):
            self.errors.append(f"fichier introuvable ({response.status}) : {response.url}")

    def _console(self, message: Any) -> None:
        if message.type != "error":
            return
        if any(text in message.text for text in IGNORED_CONSOLE):
            return
        if message.text.startswith("Failed to load resource"):  # relevé avec son adresse par _response
            return
        self.errors.append(f"console : {message.text}")

    # --- Lecture de l'état (jamais d'action) ---

    def state(self) -> dict[str, Any]:
        """Caméra, cible des contrôles, étoile et domaine choisis, angle de rotation."""
        return self.page.evaluate(
            """() => {
              const d = window.RADASTRA_DEBUG, g = d.graph;
              const c = g.camera().position, t = g.controls().target;
              const f = d.focused(), dom = d.domainFocus();
              return { cam: [c.x, c.y, c.z], target: [t.x, t.y, t.z],
                       focused: f ? f.id : null, domain: dom ? dom.id : null, angle: d.angle() };
            }"""
        )

    def star_distance(self, node_id: str) -> float:
        """Distance entre la caméra et une étoile."""
        return self.page.evaluate(
            """(id) => {
              const g = window.RADASTRA_DEBUG.graph, n = g.graphData().nodes.find((m) => m.id === id);
              const c = g.camera().position;
              return Math.hypot(c.x - n.x, c.y - n.y, c.z - n.z);
            }""",
            node_id,
        )

    def focus_distance(self, node_id: str) -> float:
        """Recul attendu devant une étoile choisie : FOCUS_DISTANCE + 4 rayons (galaxy.js, focusOn)."""
        links = self.page.evaluate(
            "(id) => window.RADASTRA_DEBUG.graph.graphData().nodes.find((n) => n.id === id).links", node_id
        )
        return 140 + 4 * 4 * (2 + links * 0.8) ** (1 / 3)

    def title_of(self, node_id: str) -> str:
        return self.page.evaluate(
            "(id) => window.RADASTRA_DEBUG.graph.graphData().nodes.find((n) => n.id === id).title",
            node_id,
        )

    def check(self) -> dict[str, Any]:
        """Garde-fous communs après chaque action : caméra finie, aucune erreur JavaScript."""
        state = self.state()
        assert all(math.isfinite(v) for v in state["cam"]), f"caméra impossible : {state['cam']}"
        assert all(math.isfinite(v) for v in state["target"]), f"cible impossible : {state['target']}"
        assert not self.errors, "erreurs JavaScript :\n" + "\n".join(self.errors)
        return state

    # --- Attentes ---

    def wait_still(self) -> None:
        """Attend que la caméra ne bouge plus (fin d'un vol), sans pause fixe au-delà de 250 ms."""
        deadline = time.monotonic() + FLIGHT_WAIT_MS / 1000
        before = self.state()["cam"]
        while time.monotonic() < deadline:
            self.page.wait_for_timeout(250)
            now = self.state()["cam"]
            # Caméra NaN : on rend la main tout de suite, check() dira pourquoi.
            if not all(math.isfinite(v) for v in now) or math.dist(now, before) < 0.5:
                return
            before = now
        raise AssertionError("la caméra bouge encore après le délai d'un vol")

    def wait_focused(self, node_id: str | None) -> None:
        """Attend que l'étoile choisie soit `node_id` (None : aucune)."""
        try:
            self.page.wait_for_function(
                "(id) => { const f = window.RADASTRA_DEBUG.focused(); return (f ? f.id : null) === id; }",
                arg=node_id,
                timeout=FLIGHT_WAIT_MS,
            )
        except sync_api.TimeoutError as error:
            state = self.state()
            raise AssertionError(
                f"étoile choisie {state['focused']!r} au lieu de {node_id!r} ; "
                f"note ouverte : {self.page.locator('#note').is_visible()}"
            ) from error

    # --- Gestes de souris ---

    def visible_stars(self) -> list[dict[str, Any]]:
        """Étoiles dessinées dans la zone libre de l'écran, les plus isolées d'abord.

        La zone libre évite la légende (à gauche), la barre et les panneaux (à droite)
        et la ligne d'aide (en bas). Une étoile isolée ne risque pas d'être cachée par
        une voisine.
        """
        return self.page.evaluate(
            """() => {
              const g = window.RADASTRA_DEBUG.graph, W = innerWidth, H = innerHeight;
              const cam = g.camera(), dir = cam.getWorldDirection(new cam.position.constructor());
              const pts = g.graphData().nodes.map((n) => {
                const s = g.graph2ScreenCoords(n.x, n.y, n.z);
                const ahead = (n.x - cam.position.x) * dir.x + (n.y - cam.position.y) * dir.y
                  + (n.z - cam.position.z) * dir.z;
                return { id: n.id, title: n.title, x: s.x, y: s.y, ahead: ahead };
              });
              const left = 260, right = W - 500, top = 90, bottom = H - 70;
              const free = pts.filter((p) => p.ahead > 0 && p.x > left && p.x < right && p.y > top && p.y < bottom);
              free.forEach((p) => {
                p.gap = Math.min(...pts.filter((q) => q !== p).map((q) => Math.hypot(q.x - p.x, q.y - p.y)));
              });
              return free.sort((a, b) => b.gap - a.gap);
            }"""
        )

    def screen_of(self, node_id: str) -> tuple[float, float]:
        point = self.page.evaluate(
            """(id) => {
              const g = window.RADASTRA_DEBUG.graph, n = g.graphData().nodes.find((m) => m.id === id);
              const s = g.graph2ScreenCoords(n.x, n.y, n.z);
              return [s.x, s.y];
            }""",
            node_id,
        )
        return point[0], point[1]

    def hover_star(self, exclude: tuple[str, ...] = ()) -> str:
        """Pose la souris sur une étoile jusqu'à voir sa fiche ; rend son identifiant.

        La position est recalculée juste avant chaque mouvement (la galaxie tourne).
        On garde l'étoile dont la fiche montre le titre : c'est bien elle que la
        bibliothèque voit sous la souris.
        """
        card = self.page.locator("#card")
        for star in [s for s in self.visible_stars() if s["id"] not in exclude][:8]:
            for _ in range(3):
                x, y = self.screen_of(star["id"])
                self.page.mouse.move(x, y, steps=2)
                try:
                    expect(card).to_be_visible(timeout=600)
                except AssertionError:
                    continue
                if card.locator("h3").inner_text().startswith(star["title"]):
                    return star["id"]
        raise AssertionError("aucune étoile n'a montré sa fiche sous la souris")

    def click_star(self, exclude: tuple[str, ...] = ()) -> str:
        """Clic souris réel sur une étoile (survol, puis clic au même endroit)."""
        node_id = self.hover_star(exclude)
        self.click_on(node_id)
        return node_id

    def click_on(self, node_id: str) -> None:
        """Clic souris sur une étoile donnée, une fois sa fiche montrée sous la souris."""
        card, title = self.page.locator("#card"), self.title_of(node_id)
        for attempt in range(4):
            x, y = self.screen_of(node_id)
            self.page.mouse.move(x + 6 - 2 * attempt, y + 6, steps=1)  # un vrai déplacement
            self.page.mouse.move(x, y, steps=2)
            try:
                expect(card).to_be_visible(timeout=800)
            except AssertionError:
                continue
            if card.locator("h3").inner_text().startswith(title):
                self.page.mouse.click(x, y)
                return
        raise AssertionError(f"l'étoile « {title} » ne montre pas sa fiche sous la souris")

    def click_void(self) -> None:
        """Clic dans le vide : un coin du ciel sans étoile."""
        for x, y in ((300, VIEWPORT["height"] - 90), (VIEWPORT["width"] - 520, 100), (300, 100)):
            free = self.page.evaluate(
                """([x, y]) => {
                  const g = window.RADASTRA_DEBUG.graph;
                  return g.graphData().nodes.every((n) => {
                    const s = g.graph2ScreenCoords(n.x, n.y, n.z);
                    return Math.hypot(s.x - x, s.y - y) > 40;
                  });
                }""",
                [x, y],
            )
            if free:
                self.page.mouse.move(x, y, steps=3)
                expect(self.page.locator("#card")).to_be_hidden()
                # La bibliothèque cherche l'objet sous la souris à l'image suivante, et pas à
                # chaque mouvement : on lui laisse quelques images, comme le ferait une main.
                self.page.wait_for_timeout(150)
                self.page.mouse.click(x, y)
                return
        raise AssertionError("aucun coin vide pour cliquer dans le vide")

    def calm(self) -> None:
        """Mode calme par son bouton : la galaxie s'arrête de tourner."""
        button = self.page.locator("#calm")
        if button.get_attribute("aria-pressed") != "true":
            button.click()
        expect(button).to_have_attribute("aria-pressed", "true")


NO_OPENING = "try { localStorage.setItem('radastra.opening', 'false'); } catch (e) {}"  # sans l'animation (E60)


def _open(browser: Any, server: str, intro: bool = False, demo_data: str | None = None) -> Galaxy:
    """Ouvre la démo dans un contexte neuf (localStorage vide) et attend les étoiles.

    Sans `intro`, l'ouverture en vol (3,8 s) est coupée comme le ferait la case des
    Réglages : les tests restent rapides. `demo_data` remplace demo-data.js (autre langue).
    """
    context = browser.new_context(viewport=VIEWPORT)
    context.add_init_script(NO_OPENING)
    if not intro:
        context.add_init_script("try { localStorage.setItem('radastra.intro', 'false'); } catch (e) {}")
    page = context.new_page()
    page.set_default_timeout(30000 * SLOW)
    if demo_data is not None:
        page.route(
            "**/demo-data.js",
            lambda route: route.fulfill(body=demo_data, content_type="application/javascript; charset=utf-8"),
        )
    galaxy = Galaxy(page)
    page.goto(f"{server}/demo.html")
    page.wait_for_function(
        "() => window.RADASTRA_DEBUG && window.RADASTRA_DEBUG.graph.graphData().nodes.length > 0",
        timeout=15000 * SLOW,
    )
    # Les étoiles sont posées et projetées à l'écran : leurs positions sont des nombres.
    page.wait_for_function(
        """() => window.RADASTRA_DEBUG.graph.graphData().nodes.every(
             (n) => Number.isFinite(n.x) && Number.isFinite(n.y) && Number.isFinite(n.z))"""
    )
    galaxy.wait_still()
    return galaxy


@pytest.fixture
def galaxy(browser: Any, server: str) -> Iterator[Galaxy]:
    """Page de démonstration propre, sans ouverture en vol."""
    opened = _open(browser, server)
    yield opened
    opened.page.context.close()


def _expect_reader(galaxy: Galaxy, node_id: str) -> None:
    """Le panneau de lecture montre la note de cette étoile."""
    note = galaxy.page.locator("#note")
    expect(note).to_be_visible()
    expect(note.locator("h3")).to_have_text(galaxy.title_of(node_id))


def _click_and_check(galaxy: Galaxy, exclude: tuple[str, ...] = ()) -> str:
    """Clic sur une étoile : note ouverte, étoile choisie, caméra finie et plus proche."""
    galaxy.check()
    node_id = galaxy.hover_star(exclude)
    before = galaxy.star_distance(node_id)  # avant le clic
    galaxy.click_on(node_id)
    galaxy.wait_focused(node_id)
    _expect_reader(galaxy, node_id)
    galaxy.wait_still()
    galaxy.check()
    after = galaxy.star_distance(node_id)
    expected = galaxy.focus_distance(node_id)
    # La caméra se pose à son recul habituel devant l'étoile (FOCUS_DISTANCE + 4 rayons).
    assert abs(after - expected) < 0.15 * expected, f"recul {after:.0f} au lieu de {expected:.0f}"
    if before > 1.5 * expected:  # de loin (vue d'ensemble) : la caméra s'est approchée
        assert after < before, f"la caméra s'est éloignée : {before:.0f} → {after:.0f}"
    return node_id


# --- Tests -----------------------------------------------------------------------------------


def test_navigateur_chargement_sans_erreur(galaxy: Galaxy) -> None:
    count = galaxy.page.evaluate("() => window.RADASTRA_DEBUG.graph.graphData().nodes.length")
    assert count > 10
    expect(galaxy.page.locator("#legend")).to_be_visible()
    expect(galaxy.page.locator("#status")).to_have_text("")
    assert galaxy.check()["focused"] is None


def test_navigateur_ouverture_en_vol_sans_erreur(browser: Any, server: str) -> None:
    """Ouverture en vol (E29) gardée : la caméra arrive sur la vue d'ensemble, finie."""
    opened = _open(browser, server, intro=True)
    try:
        opened.check()
        _click_and_check(opened)
    finally:
        opened.page.context.close()


def test_navigateur_clic_etoile_3d(galaxy: Galaxy) -> None:
    galaxy.calm()
    start = galaxy.state()["cam"]
    node_id = galaxy.click_star()
    galaxy.wait_focused(node_id)
    _expect_reader(galaxy, node_id)
    galaxy.wait_still()
    state = galaxy.check()
    assert state["cam"] != start
    assert abs(galaxy.star_distance(node_id) - galaxy.focus_distance(node_id)) < 30


def test_navigateur_clic_etoile_vue_a_plat(galaxy: Galaxy) -> None:
    galaxy.calm()
    page = galaxy.page
    page.locator("#settings-toggle").click()
    page.locator("#flat").check()
    page.locator("#settings-toggle").click()
    expect(page.locator("#settings")).to_be_hidden()
    galaxy.wait_still()
    galaxy.check()
    _click_and_check(galaxy)


def test_navigateur_clic_etoile_galaxie_en_rotation(galaxy: Galaxy) -> None:
    """Sans mode calme : la galaxie tourne pendant le clic et le vol."""
    first = galaxy.state()["angle"]
    galaxy.page.wait_for_function("(a) => window.RADASTRA_DEBUG.angle() !== a", arg=first)
    _click_and_check(galaxy)
    # La caméra suit l'étoile choisie pendant que la galaxie tourne (followFocus).
    galaxy.page.wait_for_timeout(500)
    galaxy.check()


def test_navigateur_second_clic_puis_clic_dans_le_vide(galaxy: Galaxy) -> None:
    galaxy.calm()
    node_id = _click_and_check(galaxy)
    # Second clic sur la même étoile, note ouverte : l'étoile est relâchée.
    galaxy.click_on(node_id)
    galaxy.wait_focused(None)
    expect(galaxy.page.locator("#note")).to_be_hidden()
    galaxy.wait_still()
    galaxy.check()
    # Nouvelle étoile, puis clic dans le vide : retour à la vue d'ensemble.
    _click_and_check(galaxy)
    galaxy.click_void()
    galaxy.wait_focused(None)
    expect(galaxy.page.locator("#note")).to_be_hidden()
    galaxy.wait_still()
    assert galaxy.check()["focused"] is None


def test_navigateur_deux_etoiles_de_suite(galaxy: Galaxy) -> None:
    galaxy.calm()
    first = _click_and_check(galaxy)
    second = _click_and_check(galaxy, exclude=(first,))
    assert second != first
    assert galaxy.state()["focused"] == second


def test_navigateur_molette_et_glisser(galaxy: Galaxy) -> None:
    page = galaxy.page
    cx, cy = VIEWPORT["width"] / 2 - 100, VIEWPORT["height"] / 2
    page.mouse.move(cx, cy)
    before = galaxy.state()["cam"]
    for _ in range(5):
        page.mouse.wheel(0, -200)  # zoom avant
    page.wait_for_timeout(300)
    zoomed = galaxy.check()["cam"]
    assert zoomed != before
    for _ in range(5):
        page.mouse.wheel(0, 400)  # zoom arrière
    page.wait_for_timeout(300)
    galaxy.check()
    # Glisser (rotation de la vue).
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx + 200, cy + 60, steps=12)
    page.mouse.up()
    page.wait_for_timeout(300)
    turned = galaxy.check()["cam"]
    assert turned != zoomed
    # Un glisser n'est pas un clic : aucune étoile choisie.
    assert galaxy.state()["focused"] is None
    galaxy.calm()
    _click_and_check(galaxy)


def test_navigateur_survol_montre_la_fiche(galaxy: Galaxy) -> None:
    galaxy.calm()
    node_id = galaxy.hover_star()
    card = galaxy.page.locator("#card")
    expect(card).to_be_visible()
    expect(card.locator("h3")).to_contain_text(galaxy.title_of(node_id))
    expect(card.locator(".meta")).not_to_be_empty()
    galaxy.click_void()  # la souris quitte l'étoile : la fiche disparaît
    expect(card).to_be_hidden()
    galaxy.check()


def test_navigateur_legende_domaine(galaxy: Galaxy) -> None:
    page = galaxy.page
    buttons = page.locator("#legend button.domain")
    assert buttons.count() >= 2
    domain = page.evaluate("() => window.RADASTRA_DEMO.domains.map((d) => d.id)")
    buttons.nth(1).click()
    page.wait_for_function("() => window.RADASTRA_DEBUG.domainFocus() !== null")
    chosen = galaxy.state()["domain"]
    assert chosen in domain
    galaxy.wait_still()
    galaxy.check()
    expect(buttons.nth(1)).to_have_attribute("aria-pressed", "true")
    # Un autre domaine, puis second clic : retour à la vue d'ensemble.
    buttons.nth(0).click()
    page.wait_for_function("(id) => { const d = window.RADASTRA_DEBUG.domainFocus(); return d && d.id !== id; }",
                           arg=chosen)
    galaxy.wait_still()
    galaxy.check()
    buttons.nth(0).click()
    page.wait_for_function("() => window.RADASTRA_DEBUG.domainFocus() === null")
    galaxy.wait_still()
    galaxy.check()
    # Une étoile reste cliquable après la légende.
    galaxy.calm()
    _click_and_check(galaxy)


def test_navigateur_boutons_du_haut(galaxy: Galaxy) -> None:
    page = galaxy.page
    inbox, reads, settings = page.locator("#inbox"), page.locator("#reads"), page.locator("#settings")
    proposals = page.evaluate("() => window.RADASTRA_DEMO.inbox.items.map((i) => i.title)")
    assert proposals
    # « À valider » : la boîte et ses propositions.
    page.locator("#inbox-toggle").click()
    expect(inbox).to_be_visible()
    expect(page.locator("#inbox-toggle")).to_have_attribute("aria-expanded", "true")
    expect(inbox.locator("button.proposal")).to_have_count(len(proposals))
    expect(inbox.locator("button.proposal .title").first).to_have_text(proposals[0])
    galaxy.check()
    # « Lu par Claude » ferme « À valider » (un seul panneau, E47).
    page.locator("#reads-toggle").click()
    expect(reads).to_be_visible()
    expect(inbox).to_be_hidden()
    expect(reads.locator("button.proposal").first).to_be_visible()
    galaxy.check()
    # « Réglages » ferme « Lu par Claude ».
    page.locator("#settings-toggle").click()
    expect(settings).to_be_visible()
    expect(reads).to_be_hidden()
    # « À valider » ferme les Réglages.
    page.locator("#inbox-toggle").click()
    expect(inbox).to_be_visible()
    expect(settings).to_be_hidden()
    # Échap ferme le panneau.
    page.keyboard.press("Escape")
    expect(inbox).to_be_hidden()
    page.locator("#reads-toggle").click()
    expect(reads).to_be_visible()
    page.keyboard.press("Escape")
    expect(reads).to_be_hidden()
    # Le bouton ouvre puis ferme son panneau.
    page.locator("#settings-toggle").click()
    expect(settings).to_be_visible()
    page.locator("#settings-toggle").click()
    expect(settings).to_be_hidden()
    galaxy.check()


def test_navigateur_proposition_a_valider(galaxy: Galaxy) -> None:
    """Ouvrir une proposition de la démo, puis revenir à la liste."""
    page = galaxy.page
    page.locator("#inbox-toggle").click()
    inbox = page.locator("#inbox")
    first = inbox.locator("button.proposal").first
    title = first.locator(".title").inner_text()
    first.click()
    expect(inbox.locator("button.proposal")).to_have_count(0)
    expect(inbox).to_contain_text(title)
    galaxy.check()
    back = inbox.locator("button.back")
    if back.count():
        back.first.click()
        expect(inbox.locator("button.proposal").first).to_be_visible()
    page.keyboard.press("Escape")
    expect(inbox).to_be_hidden()
    galaxy.check()


FAKE_INBOX = """() => {
  window.sent = [];
  window.item = {file: "a.md", title: "Notes", domain: "cuisine", summary: "Raison", proposed_at: "", tags: [], body: "",
    too_big: false, version: "v1", sensitive: [], change: {path: "cuisine/b/Notes.md", status: "ready", version: "n1",
      old_summary: "", new_summary: "", rows: [{kind: "old", text: "Dose : 5 mg"}, {kind: "new", text: "Dose : 50 mg"}]}};
  window.RadastraBridge.getInbox = () => Promise.resolve({items: window.item ? [window.item] : [], more: 0, domains: ["cuisine"]});
  window.RadastraBridge.keepProposal = (...args) => { window.sent.push(args); return Promise.resolve(window.answer); };
}"""


def test_navigateur_modification_proposee(galaxy: Galaxy) -> None:
    """Z5, Z7 : chemin complet, empreintes renvoyées, et avant/après remontré si la note a changé."""
    page, inbox = galaxy.page, galaxy.page.locator("#inbox")
    texts = page.evaluate("() => window.RADASTRA_DEMO.texts")
    page.evaluate(FAKE_INBOX)
    page.locator("#inbox-toggle").click()
    inbox.locator("button.proposal").click()
    expect(inbox.locator(".change .path")).to_have_text("cuisine/b/Notes.md")
    expect(inbox.locator(".diff .new .text")).to_have_text("Dose : 50 mg")
    expect(inbox.locator("select")).to_be_hidden()
    page.evaluate("""() => { window.answer = {status: "refused", reason: "note_changed"};
      window.item = JSON.parse(JSON.stringify(window.item));
      window.item.change.version = "n2"; window.item.change.rows[1].text = "Jamais 50 mg"; }""")
    inbox.locator("button.keep").click()
    expect(inbox).to_contain_text(texts["inbox_err_note_changed"])
    expect(inbox.locator(".diff .new .text")).to_have_text("Jamais 50 mg")
    page.evaluate("""() => { window.item = null;
      window.answer = {status: "kept", path: "cuisine/b/Notes.md", log: true, changed: true}; }""")
    inbox.locator("button.keep").click()
    expect(inbox.locator("button.reload")).to_be_visible()
    assert page.evaluate("() => window.sent.map((a) => a[3])") == [
        {"version": "v1", "note": "n1"}, {"version": "v1", "note": "n2"}]
    galaxy.check()


def test_navigateur_caracteres_caches(galaxy: Galaxy) -> None:
    """V13 : les caractères invisibles se voient ; accents et émojis restent intacts, sans alerte."""
    page, inbox = galaxy.page, galaxy.page.locator("#inbox")
    texts = page.evaluate("() => window.RADASTRA_DEMO.texts")
    family, heart = "\U0001F468\U0001F3FD\u200D\U0001F469\u200D\U0001F467", "\u2764\uFE0F\u200D\U0001F525"
    page.evaluate(FAKE_INBOX)
    cases = [
        (f"été\u00a0: œuf {family} {heart}\tfin", f"été\u00a0: œuf {family} {heart}\tfin", False),
        ("a\u202eb\u200bc\U000E0041d", "a[U+202E]b[U+200B]c[U+E0041]d", True),
        ("a\u200db\U000E0100", "a[U+200D]b[U+E0100]", True),
    ]
    for given, shown, warned in cases:
        page.evaluate("(text) => { delete window.item.change; window.item.body = text; }", given)
        page.locator("#inbox-toggle").click()
        inbox.locator("button.proposal").click()
        assert inbox.locator("pre.body").evaluate("(node) => node.textContent") == shown
        expect(inbox.get_by_text(texts["inbox_hidden"])).to_have_count(1 if warned else 0)
        page.keyboard.press("Escape")
        expect(inbox).to_be_hidden()
    galaxy.check()


def test_navigateur_clic_dans_le_vide_ferme_le_menu(galaxy: Galaxy) -> None:
    """E63 : le clic dans le vide ferme chaque menu ; glisser ne ferme rien ; un texte en cours est gardé."""
    page, inbox = galaxy.page, galaxy.page.locator("#inbox")
    for name in ("settings", "inbox", "reads", "search"):
        page.locator(f"#{name}-toggle").click()
        expect(page.locator(f"#{name}")).to_be_visible()
        galaxy.click_void()
        expect(page.locator(f"#{name}")).to_be_hidden()
        expect(page.locator(f"#{name}-toggle")).to_have_attribute("aria-expanded", "false")
    page.locator("#settings-toggle").click()
    page.mouse.move(300, 300)
    page.mouse.down()
    page.mouse.move(420, 340, steps=6)
    page.mouse.up()
    page.wait_for_timeout(200)
    expect(page.locator("#settings")).to_be_visible()
    page.keyboard.press("Escape")
    # Texte collé pas encore envoyé, puis correction commencée : rien n'est perdu.
    page.evaluate(FAKE_INBOX)
    page.evaluate("() => { delete window.item.change; window.item.body = 'Texte'; }")
    page.locator("#inbox-toggle").click()
    inbox.locator("button.paste-open").first.click()
    area = inbox.locator("textarea.paste-text")
    area.fill("Une longue réponse")
    galaxy.click_void()
    expect(area).to_have_value("Une longue réponse")
    area.fill("")
    galaxy.click_void()
    expect(inbox).to_be_hidden()
    page.locator("#inbox-toggle").click()
    inbox.locator("button.proposal").click()
    inbox.locator("button.fix").click()
    inbox.locator("textarea.edit-body").fill("Texte corrigé")
    galaxy.click_void()
    expect(inbox.locator(".inbox-confirm")).to_be_visible()
    expect(inbox.locator("textarea.edit-body")).to_have_value("Texte corrigé")
    galaxy.check()


def test_navigateur_recherche_entree_rapide(galaxy: Galaxy) -> None:
    """E62 : Entrée tapée vite ouvre la note des mots actuels ; une note trop récente est annoncée."""
    page = galaxy.page
    texts = page.evaluate("() => window.RADASTRA_DEMO.texts")
    page.evaluate("""() => { const real = window.RadastraBridge.searchNotes;
      window.RadastraBridge.searchNotes = (q) => q === "neuve"
        ? Promise.resolve({items: [{path: "cuisine/Pas encore.md", title: "Pas encore", line: ""}]})
        : new Promise((done) => setTimeout(done, 400)).then(() => real(q)); }""")
    page.keyboard.press("Control+f")
    search, field = page.locator("#search"), page.locator("#search input")
    field.fill("neuve")
    expect(search).to_contain_text(texts["search_newer"])
    expect(search.locator("button.reload")).to_be_visible()
    field.fill("guitare")
    first = search.locator("button.proposal").first
    expect(first).to_be_visible()
    field.fill("levain")
    field.press("Enter")
    expect(search).to_be_hidden()
    expect(page.locator("#note")).to_contain_text("evain")
    galaxy.check()


def test_navigateur_recherche(galaxy: Galaxy) -> None:
    """E62 : Ctrl+F, des mots sans accents, un clic : la note s'ouvre et son étoile est choisie."""
    page = galaxy.page
    page.keyboard.press("Control+f")
    search, field = page.locator("#search"), page.locator("#search input")
    expect(search).to_be_visible()
    expect(field).to_be_focused()
    field.fill("levain")
    first = search.locator("button.proposal").first
    expect(first).to_contain_text("evain")
    title = first.locator(".title").inner_text()
    first.click()
    expect(search).to_be_hidden()
    expect(page.locator("#note")).to_contain_text(title)
    assert galaxy.state()["focused"]
    page.locator("#search-toggle").click()
    expect(page.locator("#note")).to_be_hidden()
    expect(field).to_have_value("levain")
    field.fill("motquinexistepas")
    expect(search.locator("p.empty")).to_be_visible()
    page.locator("#inbox-toggle").click()  # E47 : un seul panneau
    expect(search).to_be_hidden()
    page.locator("#search-toggle").click()
    expect(page.locator("#inbox")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(search).to_be_hidden()
    expect(page.locator("#connect-toggle")).to_be_hidden()  # B1 : absent de la démo
    galaxy.check()


def test_navigateur_lu_par_claude_mene_a_l_etoile(galaxy: Galaxy) -> None:
    """Un clic sur une note de « Lu par Claude » vole vers son étoile et ouvre la note."""
    galaxy.calm()
    page = galaxy.page
    page.locator("#reads-toggle").click()
    first = page.locator("#reads button.proposal").first
    title = first.locator(".title").inner_text()
    first.click()
    page.wait_for_function("() => window.RADASTRA_DEBUG.focused() !== null")
    node_id = galaxy.state()["focused"]
    assert galaxy.title_of(node_id) == title
    _expect_reader(galaxy, node_id)
    expect(page.locator("#reads")).to_be_hidden()
    galaxy.wait_still()
    galaxy.check()
    assert abs(galaxy.star_distance(node_id) - galaxy.focus_distance(node_id)) < 30


def test_navigateur_chaque_reglage_puis_clic(galaxy: Galaxy) -> None:
    page = galaxy.page
    toggle = page.locator("#settings-toggle")

    def open_settings() -> None:
        if page.locator("#settings").is_hidden():
            toggle.click()
        expect(page.locator("#settings")).to_be_visible()

    def change(action: Any, label: str) -> None:
        open_settings()
        action()
        galaxy.wait_still()
        try:
            galaxy.check()
        except AssertionError as error:
            raise AssertionError(f"après le réglage « {label} » : {error}") from error

    sliders = ("spacing", "speed", "bright", "comet-pace")
    for name in sliders:
        slider = page.locator(f"#{name}")
        high = slider.get_attribute("max")
        low = slider.get_attribute("min")
        change(lambda s=slider, v=high: s.fill(v), f"{name} au maximum")
        change(lambda s=slider, v=low: s.fill(v), f"{name} au minimum")
    for name in ("sky-fixed", "flat", "comets", "links-shown", "read-marks", "twinkle", "shapes", "intro"):
        box = page.locator(f"#{name}")
        change(lambda b=box: b.click(), f"{name} (1er clic)")
    for name in ("date-format", "time-format", "theme"):
        values = page.eval_on_selector_all(f"#{name} option", "(list) => list.map((o) => o.value)")
        assert values, f"aucun choix pour {name}"
        for value in values:
            change(lambda n=name, v=value: page.select_option(f"#{n}", v), f"{name} = {value}")
    # Thème personnalisé : une couleur de domaine, puis « Réinitialiser ».
    change(lambda: page.select_option("#theme", "custom"), "thème personnalisé")
    pickers = page.locator("#custom-colors input")
    if pickers.count():
        change(lambda: pickers.first.fill("#ff00aa"), "couleur personnalisée")
        reset = page.locator("#colors-reset")
        if reset.is_visible():
            change(lambda: reset.click(), "couleurs réinitialisées")
    # Tout recoché, en vue à plat : une étoile reste cliquable.
    for name in ("sky-fixed", "comets", "links-shown", "read-marks", "twinkle", "shapes", "intro"):
        box = page.locator(f"#{name}")
        change(lambda b=box: b.click(), f"{name} (2e clic)")
    toggle.click()
    expect(page.locator("#settings")).to_be_hidden()
    galaxy.calm()
    galaxy.wait_still()
    _click_and_check(galaxy)
    # Retour en 3D, puis encore un clic.
    open_settings()
    page.locator("#flat").click()
    toggle.click()
    galaxy.wait_still()
    galaxy.check()
    _click_and_check(galaxy)


def test_navigateur_mode_calme_arrete_la_rotation(galaxy: Galaxy) -> None:
    page = galaxy.page
    first = galaxy.state()["angle"]
    page.wait_for_function("(a) => window.RADASTRA_DEBUG.angle() > a", arg=first)
    galaxy.calm()
    still = galaxy.state()["angle"]
    page.wait_for_timeout(600)
    assert galaxy.state()["angle"] == still
    # Second clic : la rotation reprend.
    page.locator("#calm").click()
    expect(page.locator("#calm")).to_have_attribute("aria-pressed", "false")
    page.wait_for_function("(a) => window.RADASTRA_DEBUG.angle() > a", arg=still)
    galaxy.check()


def test_navigateur_visite_guidee_jusqu_au_bout(galaxy: Galaxy) -> None:
    """La visite (E49 à E55), parcourue par ses boutons, options comprises."""
    page = galaxy.page
    tour = page.locator("#tour")
    # La démo n'a pas de session : ni départ automatique, ni « Revoir la visite » ;
    # on la lance comme le ferait ce bouton.
    page.evaluate("() => window.RadastraTour.start()")
    expect(tour).to_be_visible()
    seen = 0
    for _ in range(20):
        seen += 1
        galaxy.wait_still()
        galaxy.check()
        more = tour.locator("button.more")
        if more.count():
            more.click()  # « En savoir plus » : les étapes en option
            continue
        next_button = tour.locator("button.next")
        expect(next_button).to_be_visible()
        if tour.is_visible() and next_button.inner_text() == page.evaluate(
            "() => window.RADASTRA_DEMO.texts.tour_done"
        ):
            next_button.click()
            break
        next_button.click()
    expect(tour).to_be_hidden()
    assert seen == 10, f"la visite a montré {seen} étapes au lieu de 10"
    galaxy.wait_still()
    galaxy.check()
    # Après la visite, la galaxie tourne de nouveau et une étoile s'ouvre d'un clic.
    angle = galaxy.state()["angle"]
    page.wait_for_function("(a) => window.RADASTRA_DEBUG.angle() !== a", arg=angle)
    galaxy.calm()
    page.keyboard.press("Escape")  # ferme une note éventuellement restée ouverte
    _click_and_check(galaxy)


def test_navigateur_visite_guidee_au_clavier(galaxy: Galaxy) -> None:
    """→ et ← changent d'étape, « Précédent » revient, Échap quitte (E49)."""
    page = galaxy.page
    tour = page.locator("#tour")
    page.evaluate("() => window.RadastraTour.start()")
    expect(tour.locator(".count")).to_contain_text("1")
    page.keyboard.press("ArrowRight")
    expect(tour.locator(".count")).to_contain_text("2")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    expect(tour.locator(".count")).to_contain_text("4")
    tour.locator("button.prev").click()
    expect(tour.locator(".count")).to_contain_text("3")
    page.keyboard.press("ArrowLeft")
    expect(tour.locator(".count")).to_contain_text("2")
    galaxy.wait_still()
    galaxy.check()
    page.keyboard.press("Escape")
    expect(tour).to_be_hidden()
    galaxy.check()
    # « Passer » au milieu d'une autre visite.
    page.evaluate("() => window.RadastraTour.start()")
    page.keyboard.press("ArrowRight")
    tour.locator("button.skip").click()
    expect(tour).to_be_hidden()
    galaxy.wait_still()
    galaxy.check()


def test_navigateur_liens_internes_de_la_note(galaxy: Galaxy) -> None:
    galaxy.calm()
    page = galaxy.page
    note = page.locator("#note")
    # Une note avec des liens vers d'autres étoiles : le cœur de la galaxie en a toujours.
    hub = page.evaluate("() => window.RADASTRA_DEBUG.hub().id")
    page.evaluate("(id) => window.RadastraGalaxy.focusPath(id)", hub)  # ouverture, comme « Lu par Claude »
    _expect_reader(galaxy, hub)
    galaxy.wait_still()
    links = note.locator("button.wikilink")
    assert links.count() > 0, "la note du cœur n'a aucun lien cliquable"
    target_text = links.first.inner_text()
    links.first.click()
    page.wait_for_function("(id) => window.RADASTRA_DEBUG.focused().id !== id", arg=hub)
    other = galaxy.state()["focused"]
    _expect_reader(galaxy, other)
    galaxy.wait_still()
    galaxy.check()
    assert abs(galaxy.star_distance(other) - galaxy.focus_distance(other)) < 30
    assert target_text
    # Bouton de fermeture du panneau : la note se ferme, l'étoile reste choisie.
    note.locator("button.close").click()
    expect(note).to_be_hidden()
    galaxy.check()
    # Un clic sur l'étoile choisie rouvre sa note (E41).
    galaxy.click_on(other)
    _expect_reader(galaxy, other)
    # Échap ferme la note.
    page.keyboard.press("Escape")
    expect(note).to_be_hidden()
    galaxy.check()


def test_navigateur_modifier_une_note(galaxy: Galaxy) -> None:
    """« Modifier » (E43) : saisie, enregistrement en mémoire dans la démo, texte affiché."""
    galaxy.calm()
    page = galaxy.page
    node_id = _click_and_check(galaxy)
    note = page.locator("#note")
    edit = note.locator("button.edit")
    expect(edit).to_be_visible()
    edit.click()
    area = note.locator("textarea.note-editor")
    expect(area).to_be_focused()
    area.press("End")
    area.type("\nLigne ajoutée par le test.")
    note.locator("button.save").click()
    expect(note.locator(".note-body")).to_contain_text("Ligne ajoutée par le test.")
    galaxy.check()
    # Modification abandonnée par Échap : rien n'est gardé.
    note.locator("button.edit").click()
    page.locator("#note textarea.note-editor").press("Escape")
    expect(note.locator("textarea.note-editor")).to_have_count(0)
    assert galaxy.state()["focused"] == node_id
    galaxy.check()


def test_navigateur_legende_repliee(galaxy: Galaxy) -> None:
    page = galaxy.page
    fold = page.locator("#legend button.fold")
    fold.click()
    expect(page.locator("#legend button.domain").first).to_be_hidden()
    fold.click()
    expect(page.locator("#legend button.domain").first).to_be_visible()
    galaxy.check()


def test_navigateur_fenetre_redimensionnee(galaxy: Galaxy) -> None:
    galaxy.calm()
    galaxy.page.set_viewport_size({"width": 1000, "height": 700})
    galaxy.page.wait_for_timeout(300)
    galaxy.check()
    galaxy.page.set_viewport_size(VIEWPORT)
    galaxy.page.wait_for_timeout(300)
    _click_and_check(galaxy)


def test_navigateur_demo_en_anglais(browser: Any, server: str) -> None:
    """La démo n'existe qu'en français ; les textes anglais sont fabriqués ici, sans fichier."""
    from radastra.ui.demo import demo_script

    script = demo_script("en")
    opened = _open(browser, server, demo_data=script)
    try:
        texts = json.loads(script[script.index("{"): script.rindex("}") + 1])["texts"]
        expect(opened.page.locator("#settings-toggle")).to_have_text(texts["settings"])
        opened.check()
        opened.calm()
        _click_and_check(opened)
    finally:
        opened.page.context.close()


# --- Bugs trouvés à l'essai de la vraie fenêtre (2026-12-20) ---------------------------------


def _set_flat(galaxy: Galaxy, value: bool) -> None:
    """Coche ou décoche la vue à plat par les Réglages, puis les referme."""
    page = galaxy.page
    if page.locator("#settings").is_hidden():
        page.locator("#settings-toggle").click()
    box = page.locator("#flat")
    box.check() if value else box.uncheck()
    page.locator("#settings-toggle").click()
    expect(page.locator("#settings")).to_be_hidden()
    # Les étoiles se reposent, puis la caméra recadre la vue d'ensemble : sur une machine
    # lente, ce recadrage arrivait après le geste du test et l'annulait.
    page.wait_for_function("() => window.RADASTRA_DEBUG.framed()", timeout=FLIGHT_WAIT_MS * 3)
    galaxy.wait_still()


def _star_in_view(galaxy: Galaxy, node_id: str) -> None:
    """L'étoile choisie est devant la caméra, à l'écran, et la caméra ne regarde pas le vide."""
    page = galaxy.page
    page.wait_for_timeout(1500)  # les étoiles rejoignent leur place dans la nouvelle vue
    galaxy.check()
    x, y = galaxy.screen_of(node_id)
    assert 0 <= x <= VIEWPORT["width"] and 0 <= y <= VIEWPORT["height"], f"étoile hors de l'écran : {x:.0f}, {y:.0f}"
    gap = page.evaluate(
        """(id) => {
          const g = window.RADASTRA_DEBUG.graph, n = g.graphData().nodes.find((m) => m.id === id);
          const t = g.controls().target;
          return Math.hypot(t.x - n.x, t.y - n.y, t.z - n.z);
        }""",
        node_id,
    )
    assert gap < 60, f"la caméra vise à {gap:.0f} de l'étoile choisie (écran noir)"


@pytest.mark.parametrize("flat_first", [False, True], ids=["3d_vers_plat", "plat_vers_3d"])
def test_navigateur_changer_de_vue_avec_une_etoile_choisie(galaxy: Galaxy, flat_first: bool) -> None:
    """E17 : en changeant de vue, la caméra vise la nouvelle place de l'étoile choisie."""
    galaxy.calm()
    if flat_first:
        _set_flat(galaxy, True)
    node_id = _click_and_check(galaxy)
    _set_flat(galaxy, not flat_first)
    _star_in_view(galaxy, node_id)
    # Le mode calme repris puis relâché ne perd pas la galaxie.
    galaxy.page.locator("#calm").click()
    galaxy.page.wait_for_timeout(800)
    galaxy.page.locator("#calm").click()
    _star_in_view(galaxy, node_id)


@pytest.mark.parametrize("flat", [False, True], ids=["3d", "plat"])
def test_navigateur_recul_limite_a_la_molette(galaxy: Galaxy, flat: bool) -> None:
    """E56 : la molette ne recule pas au-delà de deux fois la vue d'ensemble."""
    if flat:
        _set_flat(galaxy, True)
    page = galaxy.page
    start = galaxy.state()
    overview = math.dist(start["cam"], start["target"])
    page.mouse.move(VIEWPORT["width"] / 2 - 100, VIEWPORT["height"] / 2)
    for _ in range(30):
        page.mouse.wheel(0, 400)
        page.wait_for_timeout(30)
    # Le recul s'amortit image par image : sur une machine lente (GitHub, sans carte
    # graphique), on attend que la caméra ne bouge plus au lieu d'un délai fixe.
    far, previous = 0.0, -1.0
    for _ in range(40 * SLOW):
        page.wait_for_timeout(300)
        state = galaxy.check()
        far = math.dist(state["cam"], state["target"])
        if abs(far - previous) < 0.005 * far:
            break
        previous = far
    assert far > 1.3 * overview, "la molette ne recule plus du tout"
    assert far <= 2.1 * overview, f"recul {far:.0f} pour une vue d'ensemble à {overview:.0f}"
    # La galaxie reste survolable de là.
    galaxy.calm()
    galaxy.hover_star()


def test_navigateur_echap_ferme_les_reglages(galaxy: Galaxy) -> None:
    """E47 : Échap ferme les Réglages, comme les autres panneaux."""
    page = galaxy.page
    page.locator("#settings-toggle").click()
    expect(page.locator("#settings")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#settings")).to_be_hidden()
    expect(page.locator("#settings-toggle")).to_have_attribute("aria-expanded", "false")
    galaxy.check()


def test_navigateur_pas_de_version_dans_la_demo(galaxy: Galaxy) -> None:
    """E57 : la démo n'affiche pas de version en bas des Réglages."""
    galaxy.page.locator("#settings-toggle").click()
    assert galaxy.page.locator("#app-version").count() == 0
    galaxy.check()


def test_navigateur_etoile_choisie_pendant_que_les_etoiles_se_posent(galaxy: Galaxy) -> None:
    """E17 : un clic juste après le changement de vue n'est pas annulé par le recadrage."""
    galaxy.calm()
    page = galaxy.page
    page.locator("#settings-toggle").click()
    page.locator("#flat").check()
    page.locator("#settings-toggle").click()
    page.wait_for_timeout(1500 * SLOW)  # fin du basculement, les étoiles bougent encore
    node_id = galaxy.click_star()
    galaxy.wait_focused(node_id)
    page.wait_for_timeout(6000 * SLOW)  # les étoiles ont eu le temps de se poser
    galaxy.wait_still()
    galaxy.check()
    expected = galaxy.focus_distance(node_id)
    assert galaxy.star_distance(node_id) < 1.5 * expected, "la caméra a quitté l'étoile choisie"


def test_navigateur_sans_webgl(browser: Any, server: str) -> None:
    """E58 : sans WebGL, un message remplace la galaxie ; la boîte « À valider » s'ouvre toujours."""
    context = browser.new_context(viewport=VIEWPORT)
    context.add_init_script(NO_OPENING)
    context.add_init_script("HTMLCanvasElement.prototype.getContext = function () { return null; };")
    page = context.new_page()
    page.set_default_timeout(30000 * SLOW)
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(f"{server}/demo.html")
        texts = page.evaluate("() => window.RADASTRA_DEMO.texts")
        expect(page.locator("#status")).to_have_text(texts["no_webgl"])
        page.locator("#inbox-toggle").click()
        expect(page.locator("#inbox button.proposal").first).to_be_visible()
        page.keyboard.press("Escape")
        page.locator("#settings-toggle").click()
        expect(page.locator("#settings")).to_be_visible()
        assert errors == []
    finally:
        context.close()


def test_navigateur_etoile_visee_parmi_des_voisines(galaxy: Galaxy) -> None:
    """E59 : souris au centre d'une étoile collée à une voisine : la fiche et le clic sont pour elle."""
    galaxy.calm()
    page = galaxy.page
    # Recul à la molette : les étoiles se rapprochent à l'écran et leurs sphères se touchent.
    page.mouse.move(VIEWPORT["width"] / 2 - 100, VIEWPORT["height"] / 2)
    for _ in range(30):
        page.mouse.wheel(0, 400)
        page.wait_for_timeout(30)
    galaxy.wait_still()
    pairs = page.evaluate(
        """() => {
          const g = window.RADASTRA_DEBUG.graph, W = innerWidth, H = innerHeight;
          const pts = g.graphData().nodes.map((n) => {
            const s = g.graph2ScreenCoords(n.x, n.y, n.z);
            return { id: n.id, x: s.x, y: s.y };
          }).filter((p) => p.x > 260 && p.x < W - 500 && p.y > 90 && p.y < H - 70);
          const out = [];
          pts.forEach((a, i) => pts.slice(i + 1).forEach((b) => {
            const gap = Math.hypot(a.x - b.x, a.y - b.y);
            if (gap > 2 && gap < 9) out.push([gap, a.id, b.id]);
          }));
          return out.sort((p, q) => p[0] - q[0]).slice(0, 6).map((p) => [p[1], p[2]]);
        }"""
    )
    assert pairs, "aucune paire d'étoiles voisines à l'écran"
    for pair in pairs:
        for node_id in pair:
            x, y = galaxy.screen_of(node_id)
            page.mouse.move(x + 30, y + 30)
            page.mouse.move(x, y, steps=3)
            expect(page.locator("#card h3")).to_contain_text(galaxy.title_of(node_id), timeout=3000)
    # Le clic suit la fiche.
    node_id = pairs[0][1]
    x, y = galaxy.screen_of(node_id)
    page.mouse.move(x + 30, y + 30)
    page.mouse.move(x, y, steps=3)
    expect(page.locator("#card h3")).to_contain_text(galaxy.title_of(node_id), timeout=3000)
    page.mouse.click(x, y)  # comme une personne : quand la fiche montre la bonne étoile
    galaxy.wait_focused(node_id)
    galaxy.check()


# --- Animation du logo au lancement (E60) -----------------------------------------------------


# La plongée dure une seconde : sur une machine de GitHub sans carte graphique, une seule image peut
# prendre plus longtemps, et la plongée est sautée. La vidéo ralentit donc cinq fois après son début.
SLOW_DIVE = """
    (function slow() {
      const video = document.querySelector('#opening video');
      if (video && video.currentTime > 0.5 && video.playbackRate === 1) video.playbackRate = 0.2;
      requestAnimationFrame(slow);
    })();
"""


@pytest.fixture
def opening_page(browser: Any, server: str) -> Iterator[Any]:
    """Démo ouverte sans rien couper : l'animation du logo se joue."""
    context = browser.new_context(viewport=VIEWPORT)
    context.add_init_script(SLOW_DIVE)
    page = context.new_page()
    page.set_default_timeout(30000 * SLOW)
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{server}/demo.html", wait_until="commit")
    page.wait_for_function("() => window.RadastraOpening")
    yield page
    assert errors == []
    context.close()


def _wait_opened(page: Any) -> None:
    """Animation retirée, menus revenus."""
    page.wait_for_function("() => !document.getElementById('opening') && !document.body.className")


def test_animation_du_logo_puis_galaxie(opening_page: Any) -> None:
    """E60 : l'animation se joue, s'efface seule, la galaxie arrive et les menus répondent."""
    page = opening_page
    page.wait_for_function("() => document.querySelector('#opening video').currentTime > 0.5")
    # La plongée a bien lieu : la fenêtre ronde s'ouvre sur la galaxie.
    page.wait_for_function("() => { const o = document.getElementById('opening'); return o && o.style.maskImage; }")
    _wait_opened(page)
    page.wait_for_function("() => window.RADASTRA_DEBUG.framed()")
    page.locator("#settings-toggle").click()
    expect(page.locator("#logo-opening")).to_be_checked()


def test_animation_du_logo_camera_tout_droit(browser: Any, server: str) -> None:
    """E60 : la galaxie apparaît au centre du cœur de l'étoile, et la caméra avance sans tourner."""
    context = browser.new_context(viewport=VIEWPORT)
    context.add_init_script(SLOW_DIVE)
    context.add_init_script("""
        window.path = [];
        (function look() {
          const o = document.getElementById('opening'), debug = window.RADASTRA_DEBUG;
          const hole = o && /at 50% ([-\\d.]+)px/.exec(o.style.maskImage || '');
          if (hole && debug && debug.framed()) {
            const camera = debug.graph.camera(), at = debug.graph.controls().target;
            camera.updateMatrixWorld();
            const q = camera.quaternion;
            path.push({ star: parseFloat(hole[1]), turn: [q.x, q.y, q.z, q.w], position: camera.position.toArray(), at: at.toArray() });
          }
          requestAnimationFrame(look);
        })();
    """)
    page = context.new_page()
    page.set_default_timeout(30000 * SLOW)
    page.goto(f"{server}/demo.html", wait_until="commit")
    page.wait_for_function("() => window.path.length > 0")
    _wait_opened(page)
    path = page.evaluate("() => window.path")
    # Fin de l'arrivée : la caméra vise le cœur de la galaxie.
    page.wait_for_function("""() => {
      const at = window.RADASTRA_DEBUG.graph.controls().target.toArray().join();
      const still = window.lastAt === at; window.lastAt = at; return still;
    }""", polling=300)
    heart = page.evaluate("() => window.RADASTRA_DEBUG.graph.controls().target.toArray()")
    fov = page.evaluate("() => window.RADASTRA_DEBUG.graph.camera().fov")
    context.close()
    assert path  # deux ou trois images seulement sur une machine lente
    first = path[0]["turn"]
    half = VIEWPORT["height"] / 2
    for step in path:
        assert step["turn"] == pytest.approx(first, abs=1e-4)  # aucune rotation
        # Place du cœur de la galaxie à l'écran : écart à la visée, rapporté à la distance.
        gap, distance = math.dist(step["at"], heart), math.dist(step["position"], step["at"])
        galaxy_y = half - gap / distance / math.tan(math.radians(fov / 2)) * half
        assert step["star"] == pytest.approx(galaxy_y, abs=1)
    assert path[0]["star"] < half * 0.7  # l'étoile est bien dans le haut de la fenêtre


@pytest.mark.parametrize("gesture", ["clic", "touche"])
def test_animation_du_logo_passee(opening_page: Any, gesture: str) -> None:
    """E60 : un clic ou une touche passe l'animation, sans toucher à ce qui est dessous."""
    page = opening_page
    assert page.evaluate("() => window.RadastraOpening.playing()") is True
    if gesture == "clic":
        page.mouse.click(VIEWPORT["width"] / 2, VIEWPORT["height"] / 2)
    else:
        page.keyboard.press("Escape")
    assert page.evaluate("() => window.RadastraOpening.playing()") is False
    _wait_opened(page)
    page.wait_for_function("() => window.RADASTRA_DEBUG && window.RADASTRA_DEBUG.framed()")
    assert page.evaluate("() => window.RADASTRA_DEBUG.focused()") is None


def test_animation_du_logo_reglage(opening_page: Any) -> None:
    """E60 : décochée, elle ne se joue plus au lancement suivant ; une page rechargée ne la rejoue jamais."""
    page = opening_page
    page.keyboard.press("Escape")
    _wait_opened(page)
    page.reload()
    page.wait_for_function("() => window.RADASTRA_DEBUG")
    assert page.locator("#opening").count() == 0  # rechargée : déjà vue
    page.locator("#settings-toggle").click()
    page.locator("#logo-opening").uncheck()
    other = page.context.new_page()  # nouveau lancement : autre sessionStorage, mêmes réglages
    other.goto(page.url)
    other.wait_for_function("() => window.RADASTRA_DEBUG")
    assert other.locator("#opening").count() == 0
    other.locator("#settings-toggle").click()
    other.locator("#logo-opening").check()
    third = page.context.new_page()
    third.goto(page.url, wait_until="commit")
    third.wait_for_function("() => window.RadastraOpening && window.RadastraOpening.playing()")


def test_animation_du_logo_absente(browser: Any, server: str) -> None:
    """E60 : sans la vidéo, ou si le système veut moins d'animations, la fenêtre s'ouvre normalement."""
    for broken in (True, False):
        context = browser.new_context(viewport=VIEWPORT, reduced_motion="no-preference" if broken else "reduce")
        page = context.new_page()
        page.set_default_timeout(30000 * SLOW)
        if broken:
            page.route("**/opening.webm", lambda route: route.abort())
        page.goto(f"{server}/demo.html")
        _wait_opened(page)
        page.wait_for_function("() => window.RADASTRA_DEBUG && window.RADASTRA_DEBUG.framed()")
        context.close()
