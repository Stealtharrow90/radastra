"""Vraie fenêtre de Radastra (pywebview), ouverte et pilotée comme par une personne.

Les tests au clic (test_ui_browser) passent par la page de démonstration dans un
navigateur ; ici, c'est la fenêtre réelle, avec son pont vers Python : la galaxie
s'affiche (E1, E10), « Garder » écrit la note (V1), « Refuser » range la
proposition (V7), « Changer de coffre » installe un nouveau coffre (J1 à J8).

Sans moteur de fenêtre (WebView2 sous Windows, WebKit sous macOS, Qt ou GTK
sous Linux), ces tests sont sautés ; RADASTRA_REQUIRE_WINDOW=1 les fait échouer
à la place (machines de GitHub). Sur GitHub, chaque test tourne dans son propre
programme : sous Linux, Qt plante si un programme rouvre une fenêtre après en
avoir fermé une (ce que Radastra ne fait jamais).
"""

import os
import sys
import threading
import time
from pathlib import Path

import pytest

from radastra.config import Config
from radastra.i18n import set_language, t
from radastra.inbox import write_proposal
from radastra.ui import app

SLOW = 3 if os.environ.get("CI") else 1
WAIT_S = 30 * SLOW


@pytest.fixture(autouse=True)
def french():
    set_language("fr")


def _engine_missing() -> str | None:
    """Raison de sauter les tests si aucun moteur de fenêtre n'est utilisable, sinon None."""
    try:
        import webview  # noqa: F401
    except ImportError:
        return "pywebview absent"
    if sys.platform.startswith("linux"):
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return "aucun écran (DISPLAY)"
        try:
            import qtpy  # noqa: F401
        except ImportError:
            try:
                import gi  # noqa: F401
            except ImportError:
                return "ni Qt ni GTK"
    return None


@pytest.fixture(autouse=True)
def engine():
    reason = _engine_missing()
    if reason:
        stop = pytest.fail if os.environ.get("RADASTRA_REQUIRE_WINDOW") else pytest.skip
        stop(f"vraie fenêtre impossible : {reason}")


class Window:
    """La fenêtre ouverte, vue depuis le test : du JavaScript lu ou exécuté dans la page."""

    def __init__(self, native):
        self.native = native

    def js(self, code: str):
        return self.native.evaluate_js(code)

    def wait(self, code: str, what: str, timeout: float = WAIT_S):
        """Attend qu'une expression JavaScript soit vraie ; échoue en disant ce qu'on attendait."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            value = self.js(f"(function () {{ try {{ return !!({code}); }} catch (e) {{ return null; }} }})()")
            if value:
                return value
            time.sleep(0.2)
        raise AssertionError(f"délai dépassé : {what}")

    def click(self, selector: str, what: str) -> None:
        # Visible et actif : comme une personne, on ne clique que ce qui est à l'écran.
        found = f"document.querySelector({selector!r})"
        self.wait(f"{found} && !{found}.disabled && {found}.getClientRects().length > 0", what)
        self.js(f"document.querySelector({selector!r}).click()")

    def text(self) -> str:
        return self.js("document.body.innerText") or ""


def open_window(config: Config | None, steps, monkeypatch: pytest.MonkeyPatch, home: Path | None = None) -> None:
    """Ouvre la vraie fenêtre (run_ui), joue `steps` dedans, puis la ferme.

    pywebview.start garde la main jusqu'à la fermeture : les étapes tournent dans
    le fil que start() lance lui-même (`func`), comme le prévoit pywebview.
    """
    import webview

    original = webview.start
    errors: list[BaseException] = []

    def start(*args, **kwargs):
        def drive():
            native = webview.windows[0]
            try:
                if not native.events.loaded.wait(WAIT_S):
                    raise AssertionError("la page ne s'est jamais chargée")
                window = Window(native)
                window.wait("window.pywebview && window.pywebview.api && window.pywebview.api.get_graph",
                            "le pont vers Python")
                steps(window)
            except BaseException as error:  # rapporté au test après la fermeture
                errors.append(error)
            finally:
                native.destroy()

        kwargs["func"] = drive
        return original(*args, **kwargs)

    monkeypatch.setattr(webview, "start", start)
    watchdog = threading.Timer(WAIT_S * 6, lambda: [w.destroy() for w in list(webview.windows)])
    watchdog.daemon = True
    watchdog.start()
    try:
        code = app.run_ui(config, home)
    finally:
        watchdog.cancel()
    if errors:
        raise errors[0]
    assert code == 0


def write_note(root: Path, relative: str, title: str) -> None:
    path = root.joinpath(*relative.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\ntitle: \"{title}\"\nsummary: résumé de {title}\n---\nTexte de {title}.\n",
                    encoding="utf-8")


@pytest.fixture
def vault(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Config:
    """Un petit coffre réel, sa configuration à part (jamais celle de la personne)."""
    monkeypatch.setenv("RADASTRA_CONFIG", str(tmp_path / "config" / "config.toml"))
    root = tmp_path / "coffre"
    write_note(root, "cuisine/Pain au levain.md", "Pain au levain")
    write_note(root, "jardin/Bouture de figuier.md", "Bouture de figuier")
    return Config(vault_path=root.resolve())


def test_fenetre_montre_la_galaxie(vault: Config, monkeypatch) -> None:
    """E1 : la vraie fenêtre s'ouvre, reçoit le coffre par le pont et le dessine."""

    def steps(window: Window) -> None:
        window.wait("document.querySelector('#galaxy canvas')", "le dessin de la galaxie")
        window.wait("document.getElementById('legend').innerText.indexOf('jardin') >= 0",
                    "les domaines dans la légende")

    open_window(vault, steps, monkeypatch)


def _open_proposal(window: Window) -> None:
    window.click("#inbox-toggle", "le bouton de la boîte à valider")
    window.click("#inbox button.proposal", "la proposition dans la liste")
    window.wait("document.querySelector('#inbox select.domain')", "le choix du domaine")


def test_fenetre_garder_une_proposition(vault: Config, monkeypatch) -> None:
    """V1 : « Garder » dans la vraie fenêtre écrit la note dans le domaine choisi."""
    write_proposal(vault, "Levain liquide", "Garder un levain liquide", "Nourrir chaque jour.", "cuisine")

    def steps(window: Window) -> None:
        _open_proposal(window)
        window.click("#inbox button.keep", "le bouton Garder")
        window.wait("document.querySelector('#inbox .notice') && "
                    "document.querySelector('#inbox .notice').innerText.indexOf('Levain liquide') >= 0",
                    "le message de note gardée")

    open_window(vault, steps, monkeypatch)
    note = vault.vault_path / "cuisine" / "Levain liquide.md"
    assert note.is_file()
    assert "Nourrir chaque jour." in note.read_text(encoding="utf-8")


def test_fenetre_refuser_une_proposition(vault: Config, monkeypatch) -> None:
    """V7 : « Refuser » (deux clics) range la proposition, sans la supprimer ni écrire de note."""
    name = write_proposal(vault, "Idée refusée", "Une idée", "À ranger.", "jardin")

    def steps(window: Window) -> None:
        _open_proposal(window)
        window.click("#inbox button.refuse", "le bouton Refuser")
        window.wait("document.querySelector('#inbox button.refuse.armed')", "la demande de confirmation")
        window.click("#inbox button.refuse", "la confirmation du refus")
        window.wait("document.querySelector('#inbox .notice') && "
                    "document.querySelector('#inbox .notice').innerText.indexOf('Idée refusée') >= 0",
                    "le message de proposition refusée")

    open_window(vault, steps, monkeypatch)
    refused = list(vault.vault_path.rglob(Path(name).name))
    assert refused and all("refus" in str(path.parent) for path in refused)
    assert not (vault.vault_path / "jardin" / "Idée refusée.md").exists()


def test_fenetre_changer_de_coffre(vault: Config, tmp_path: Path, monkeypatch) -> None:
    """J1 à J8 : dossier vide choisi, coffre de départ accepté, la fenêtre montre le nouveau coffre."""
    fresh = tmp_path / "nouveau coffre"
    fresh.mkdir()
    # Le sélecteur de dossiers du système ne se pilote pas : il répond ce dossier.
    monkeypatch.setattr(app.Bridge, "_ask_folder", lambda self: fresh)

    def steps(window: Window) -> None:
        window.click("#settings-toggle", "le bouton des Réglages")
        window.click("#vault-choose", "le bouton Changer de coffre")
        window.wait("!document.getElementById('choose').hidden", "la question du dossier vide")
        window.click("#choose .bar button.main", "l'accord pour le coffre de départ")
        # La page se recharge sur le nouveau coffre (J7) puis prévient de redémarrer Claude (J8).
        window.wait("!document.getElementById('session').hidden && "
                    f"document.getElementById('session').innerText.indexOf({t('ui.vault_changed')[:20]!r}) >= 0",
                    "le bandeau « coffre changé »")

    open_window(vault, steps, monkeypatch)
    assert any(fresh.rglob("*.md")), "le coffre de départ n'a pas été copié"
    config_text = (tmp_path / "config" / "config.toml").read_text(encoding="utf-8")
    assert "nouveau coffre" in config_text


def test_fenetre_recherche_et_branchement(tmp_path, monkeypatch):
    """E62, B1, B4 : chercher une note, puis brancher Claude de bureau (dossiers inventés)."""
    import json

    from radastra import connect

    vault = tmp_path / "coffre"
    (vault / "cuisine").mkdir(parents=True)
    (vault / "cuisine" / "Pain.md").write_text("---\ntitle: Pain\n---\nLe levain est prêt.\n", encoding="utf-8")
    settings = tmp_path / "Claude" / connect.FILE_NAME
    settings.parent.mkdir()
    settings.write_text('{"preferences": {"a": 1}}', encoding="utf-8")
    monkeypatch.setattr(connect, "config_candidates", lambda: [settings])
    monkeypatch.setattr(connect, "server_command", lambda: sys.executable)

    def steps(window: Window) -> None:
        window.click("#connect-toggle", "le bouton « Brancher à Claude »")
        window.click("#connect button.keep", "« Brancher Claude de bureau »")
        window.wait("document.getElementById('connect-toggle').hidden", "le bouton de la barre disparaît (B8)")
        window.click("#search-toggle", "le bouton « Rechercher »")
        window.js("(function () { var f = document.querySelector('#search input'); f.value = 'LEVAIN pret';"
                  " f.dispatchEvent(new Event('input')); })()")
        window.click("#search button.proposal", "la note trouvée")
        window.wait("document.getElementById('note').innerText.indexOf('levain') >= 0", "la note s'ouvre")

    open_window(Config(vault_path=vault.resolve()), steps, monkeypatch, home=tmp_path / "radastra")
    data = json.loads(settings.read_text(encoding="utf-8"))
    assert data["preferences"] == {"a": 1}
    assert data["mcpServers"]["radastra"]["command"] == sys.executable


def test_fenetre_appliquer_une_modification(vault: Config, monkeypatch) -> None:
    """Z5, Z7 : l'avant et l'après, puis « Appliquer » écrit la note."""
    from radastra.changes import propose_change

    propose_change(vault, "cuisine/Pain au levain.md", "Plus précis", "Texte de Pain au levain.", "Cuire 45 minutes.")

    def steps(window: Window) -> None:
        window.click("#inbox-toggle", "le bouton de la boîte à valider")
        window.click("#inbox button.proposal", "la proposition dans la liste")
        window.wait("document.querySelector('#inbox .diff .old .text').innerText === 'Texte de Pain au levain.'", "l'avant")
        window.wait("document.querySelector('#inbox .diff .new .text').innerText === 'Cuire 45 minutes.'", "l'après")
        window.click("#inbox button.keep", "le bouton Appliquer")
        window.wait("document.querySelector('#inbox .notice').innerText.indexOf('est modifiée') >= 0", "le compte rendu")

    open_window(vault, steps, monkeypatch)
    text = (vault.vault_path / "cuisine" / "Pain au levain.md").read_text(encoding="utf-8")
    assert text.endswith("---\nCuire 45 minutes.\n")
