"""Fenêtre de bureau « galaxie » : `radastra --ui` (section 22).

pywebview ouvre une vraie fenêtre (moteur Edge WebView2 sous Windows) qui
affiche une page locale. Les données passent par le pont `js_api` : la page
appelle `window.pywebview.api.get_graph()`, Python répond. Aucun serveur web,
aucun port réseau (E1). Le fichier est ouvert par son chemin absolu : pywebview
ne démarre alors pas son petit serveur HTTP interne.
"""

import json
import logging
import sys
from pathlib import Path

from radastra.config import Config
from radastra.i18n import t

WEB_DIR = Path(__file__).resolve().parent / "web"
PAGE = WEB_DIR / "index.html"
RELEASES_URL = "https://github.com/Stealtharrow90/radastra/releases"  # E61 : seule adresse ouverte par la fenêtre

# E35 : place de la fenêtre, gardée dans le dossier « fenetre » (E15), jamais dans le coffre.
WINDOW_FILE = "position.json"
DEFAULT_SIZE = (1280, 820)
MIN_SIZE = (400, 300)
MAX_SIDE = 20000  # au-delà, le fichier est abîmé : taille par défaut


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)  # True n'est pas une taille


def load_window_state(storage: Path | None) -> dict:
    """Lit la place de la fenêtre ; ne garde que les valeurs valides ({} sinon)."""
    if storage is None:
        return {}
    try:
        data = json.loads((storage / WINDOW_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    state: dict = {}
    width, height = data.get("width"), data.get("height")
    if _is_int(width) and _is_int(height) and MIN_SIZE[0] <= width <= MAX_SIDE and MIN_SIZE[1] <= height <= MAX_SIDE:
        state["width"], state["height"] = width, height
    x, y = data.get("x"), data.get("y")
    if _is_int(x) and _is_int(y):
        state["x"], state["y"] = x, y
    if data.get("maximized") is True:
        state["maximized"] = True
    return state


def save_window_state(storage: Path | None, state: dict) -> None:
    """Écrit la place de la fenêtre d'un coup (fichier temporaire puis remplacement).

    Une erreur d'écriture est ignorée : fermer la fenêtre ne doit jamais échouer.
    """
    if storage is None:
        return
    try:
        storage.mkdir(parents=True, exist_ok=True)
        temporary = storage / (WINDOW_FILE + ".tmp")
        temporary.write_text(json.dumps(state), encoding="utf-8")
        temporary.replace(storage / WINDOW_FILE)
    except OSError:
        pass


def on_a_screen(x: int, y: int, screens) -> bool:
    """Le haut de la fenêtre (barre de titre) tombe-t-il sur un écran branché ?

    Sinon (écran débranché depuis), la fenêtre s'ouvrirait hors de vue : on la
    laisse alors se centrer.
    """
    return any(s.x <= x + 50 < s.x + s.width and s.y <= y + 10 < s.y + s.height for s in screens)


def window_options(state: dict, screens) -> dict:
    """Arguments de create_window tirés de la place gardée."""
    options = {
        "width": state.get("width", DEFAULT_SIZE[0]),
        "height": state.get("height", DEFAULT_SIZE[1]),
        "maximized": state.get("maximized", False),
    }
    if "x" in state and on_a_screen(state["x"], state["y"], screens):
        options["x"], options["y"] = state["x"], state["y"]
    return options


def win32_rect(native) -> tuple[int, int, int, int, bool]:
    """Place de la fenêtre lue directement auprès de Windows, en pixels physiques.

    WinForms ne voit pas toujours qu'une fenêtre a été collée à un bord de
    l'écran (« Aero Snap ») : sa position restait l'ancienne. Windows, lui, la
    connaît : GetWindowRect pour une fenêtre normale ou collée ;
    GetWindowPlacement (place normale) pour une fenêtre agrandie ou réduite.
    Renvoie (x, y, largeur, hauteur, agrandie).
    """
    import ctypes
    from ctypes import wintypes

    class WindowPlacement(ctypes.Structure):
        _fields_ = [
            ("length", wintypes.UINT), ("flags", wintypes.UINT), ("showCmd", wintypes.UINT),
            ("ptMinPosition", wintypes.POINT), ("ptMaxPosition", wintypes.POINT),
            ("rcNormalPosition", wintypes.RECT),
        ]

    user32 = ctypes.windll.user32
    hwnd = wintypes.HWND(native.Handle.ToInt64())
    maximized = bool(user32.IsZoomed(hwnd))
    if maximized or user32.IsIconic(hwnd):
        placement = WindowPlacement()
        placement.length = ctypes.sizeof(WindowPlacement)
        if not user32.GetWindowPlacement(hwnd, ctypes.byref(placement)):
            raise OSError("GetWindowPlacement")
        rect = placement.rcNormalPosition
    else:
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            raise OSError("GetWindowRect")
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top, maximized


def read_window_state(window, rect_reader=None) -> dict:
    """Place de la fenêtre au moment de la fermeture, en pixels logiques.

    Agrandie ou réduite, c'est sa place normale qui est gardée, avec
    l'indication « agrandie » ; collée à un bord, sa place réelle. Sans
    fenêtre Windows (autre système, ou lecture impossible), on lit ce que
    pywebview donne.
    """
    native = getattr(window, "native", None)
    try:
        x, y, width, height, maximized = (rect_reader or win32_rect)(native)
        scale = native._scale or 1  # pixels physiques → logiques, comme pywebview
        return {
            "x": int(x / scale), "y": int(y / scale),
            "width": int(width / scale), "height": int(height / scale),
            "maximized": maximized,
        }
    except Exception:
        return {"x": window.x, "y": window.y, "width": window.width, "height": window.height, "maximized": False}


def open_in_file_manager(folder: Path) -> None:
    """Montre un dossier dans l'explorateur du système (Windows, macOS, Linux)."""
    import os
    import subprocess

    if sys.platform == "win32":
        os.startfile(folder)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])


class Bridge:
    """Ce que la page peut demander à Python (E2, E43, E51, K9 à K12, V1 à V12, C1 à C11).

    Écrivent : save_note (une note de la galaxie), reset_example (la copie du
    coffre d'exemple, jamais un autre dossier), choose_vault et confirm_vault
    (la configuration, et le coffre de départ dans un dossier vide choisi par la
    personne), keep_proposal (une proposition de la boîte devient une note, et
    une ligne du journal), refuse_proposal (la proposition est rangée dans la
    boîte, jamais supprimée) et paste_proposals (des propositions déposées dans
    la boîte, jamais dans les notes). open_example et open_real changent seulement le
    coffre affiché. connect_claude ajoute une entrée aux réglages de Claude de bureau,
    au clic de la personne, avec une copie de sécurité (section 30).

    pywebview expose toutes les méthodes publiques de cet objet : n'en ajouter
    aucune sans l'inscrire dans la spécification et dans test_ui.
    """

    def __init__(self, config: Config | None, home: Path | None = None):
        # « _ » : attributs privés, jamais exposés à la page.
        self._real = config  # le coffre de la configuration ; None au premier lancement
        if home is None and config is not None and config.ui_storage is not None:
            home = config.ui_storage.parent
        self._home = home  # dossier de Radastra : la copie de l'exemple y est rangée
        self._example: str | None = None  # langue du coffre d'exemple affiché, sinon None
        self._config = config
        self._index = None  # index de recherche (E62), construit à la première recherche
        self._window = None  # fenêtre de pywebview, pour le sélecteur de dossiers (J1)
        self._pending: tuple[Path, str] | None = None  # dossier choisi qui attend une confirmation (J2, J3)
        self._changed = False  # coffre changé pendant ce lancement : Claude doit être redémarré (J8)
        if config is None:
            self._show_example()

    def _show_example(self) -> None:
        from radastra.example import copy_config, example_language, make_copy
        from radastra.i18n import current_language

        language = example_language(current_language())
        make_copy(self._home, language)
        self._config = copy_config(self._home, language)
        self._example = language

    def get_graph(self) -> dict:
        from radastra.ui.graph import graph_data

        data = graph_data(self._config)
        # K9, K12 : la page sait si elle montre l'exemple, pour le bandeau et les boutons.
        data["session"] = {
            "example": self._example is not None,
            "person": {"fr": "Camille", "en": "Alex"}.get(self._example or "", ""),
            "has_real": self._real is not None,
            "can_open_example": self._home is not None,
            "vault_changed": self._changed and self._example is None,
        }
        return data

    def open_example(self) -> dict:
        """Affiche la copie du coffre d'exemple (faite si besoin) ; la page se recharge ensuite (K12)."""
        if self._home is None:
            return {"ok": False}
        try:
            self._show_example()
        except OSError:
            return {"ok": False}
        return {"ok": True}

    def open_real(self) -> dict:
        """Revient au coffre de la configuration, s'il y en a un (K12)."""
        if self._real is None:
            return {"ok": False}
        self._config, self._example = self._real, None
        return {"ok": True}

    def choose_vault(self) -> dict:
        """Ouvre le sélecteur de dossiers du système, puis vérifie le dossier choisi (J1 à J5).

        Un dossier qui a déjà des notes est utilisé tout de suite. Vide ou sans note,
        il attend la réponse de la personne (confirm_vault). Le chemin ne vient
        jamais de la page : seulement du sélecteur, ouvert ici.
        """
        from radastra.choose_vault import NOTES, folder_state, refusal

        self._pending = None
        folder = self._ask_folder()
        if folder is None:
            return {"status": "cancelled"}
        reason = refusal(folder, self._home)
        if reason is not None:
            return {"status": "refused", "reason": reason}
        try:
            state = folder_state(folder)
        except OSError:
            return {"status": "failed"}
        if state == NOTES:
            return self._use_vault(folder)
        self._pending = (folder, state)
        return {"status": state, "name": folder.name}

    def confirm_vault(self, starter: bool) -> dict:
        """Répond à la question sur le dossier choisi : coffre de départ (dossier vide) ou tel quel (J2, J3)."""
        from radastra.choose_vault import EMPTY, copy_starter
        from radastra.example import example_language
        from radastra.i18n import current_language

        pending, self._pending = self._pending, None
        if pending is None:
            return {"status": "failed"}
        folder, state = pending
        if starter is True:
            if state != EMPTY:
                return {"status": "failed"}
            try:
                copy_starter(folder, example_language(current_language()))
            except OSError:
                return {"status": "failed"}
        return self._use_vault(folder)

    def _ask_folder(self) -> Path | None:
        """Sélecteur de dossiers du système, ouvert près du coffre actuel ; None si la personne annule."""
        import webview

        window = self._window or (webview.windows[0] if webview.windows else None)
        if window is None:
            return None
        start = self._real.vault_path.parent if self._real is not None else Path.home()
        chosen = window.create_file_dialog(webview.FileDialog.FOLDER, directory=str(start))
        if not chosen:
            return None
        return Path(chosen[0] if isinstance(chosen, (list, tuple)) else chosen)

    def _use_vault(self, folder: Path) -> dict:
        """Écrit le coffre dans la configuration et l'affiche ; rien n'est changé en cas d'échec (J6 à J8)."""
        from radastra.choose_vault import vault_language, write_vault
        from radastra.config import ConfigError, ConfigMissing, expected_config_path, find_config_path

        try:
            path = find_config_path()
        except ConfigMissing:
            path = expected_config_path()
        except ConfigError:  # plusieurs copies possibles : on ne choisit jamais au hasard (C5)
            return {"status": "failed"}
        try:
            config = write_vault(path, folder, vault_language(folder))
        except (OSError, ValueError, ConfigError):
            return {"status": "failed"}
        self._real = self._config = config
        self._example = None
        self._changed = True
        return {"status": "done"}

    def open_config_folder(self) -> dict:
        """Ouvre le dossier de Radastra dans l'explorateur de fichiers (visite guidée, E51).

        Toujours ce dossier-là, jamais un chemin venu de la page. Il est créé s'il manque.
        """
        if self._home is None:
            return {"ok": False}
        try:
            self._home.mkdir(parents=True, exist_ok=True)
            open_in_file_manager(self._home)
        except OSError:
            return {"ok": False}
        return {"ok": True}

    def reset_example(self) -> dict:
        """Remet à neuf la copie de l'exemple affichée ; refusé sur un vrai coffre (K10, K11)."""
        from radastra.example import copy_config, reset_copy

        if self._example is None:
            return {"ok": False}
        try:
            reset_copy(self._home, self._example)
        except OSError:
            return {"ok": False}
        self._config = copy_config(self._home, self._example)
        return {"ok": True}

    def get_inbox(self) -> dict:
        """Propositions en attente dans la boîte à valider (E36), en lecture seule."""
        from radastra.inbox import pending_proposals

        from radastra.validate import existing_domains

        result = pending_proposals(self._config)
        result["domains"] = existing_domains(self._config)  # pour choisir où garder (V2)
        if not result.get("unavailable"):
            from radastra.bootstrap import import_prompt

            result["import_prompt"] = import_prompt(self._config)  # message pour claude.ai (I2, I3)
            if self._example is None:  # jamais de règles durables pour une copie de l'exemple (R1)
                from radastra.write_rules import write_rules

                result["write_rules"] = write_rules(self._config)
        return result

    def keep_proposal(self, file: str, domain: str, new_domain: bool, correction: dict | None,
                      confirmed: bool) -> dict:
        """Garde une proposition de la boîte, corrigée ou non : elle devient une note du domaine choisi (V1 à V12)."""
        from radastra.validate import keep_proposal

        return keep_proposal(self._config, file, domain, new_domain is True,
                             correction=correction, confirmed=confirmed is True)

    def refuse_proposal(self, file: str) -> dict:
        """Range une proposition dans le dossier des refus de la boîte, sans la supprimer (V7)."""
        from radastra.validate import refuse_proposal

        return refuse_proposal(self._config, file)

    def paste_proposals(self, text: str) -> dict:
        """Dépose dans la boîte les notes d'une réponse de Claude collée dans la fenêtre (C1 à C11)."""
        from radastra.paste import paste_proposals

        return paste_proposals(self._config, text)

    def get_reads(self) -> dict:
        """Notes lues par Claude depuis 2 heures (E38), en lecture seule ; inventées sur l'exemple (K5, K12)."""
        if self._example is not None:
            from radastra.example import reads_now

            return reads_now(self._example)
        from radastra.reads import recent

        return recent(self._config)

    def get_note(self, path: str) -> dict:
        """Texte d'une note de la galaxie (E41) ; aucun autre fichier, lecture seule."""
        from radastra.ui.reader import note_text

        return note_text(self._config, path)

    def search_notes(self, query: str) -> dict:
        """Notes de la galaxie qui contiennent tous les mots cherchés (E62), en lecture seule."""
        from radastra.index import VaultIndex

        if not isinstance(query, str) or len(query) > 200:
            return {"items": []}
        if self._index is None or self._index.config is not self._config:
            self._index = VaultIndex(self._config)
        hits = self._index.search(query)
        return {"items": [{"path": hit.path, "title": hit.title, "line": hit.line[:200]} for hit in hits]}

    def get_connection(self) -> dict:
        """Claude de bureau est-il branché à Radastra (B1) ? Lecture seule."""
        from radastra.connect import status

        if self._real is None:
            return {"desktop": "no_vault", "path": "", "command": "", "code": ""}
        return status(self._config_file())

    def connect_claude(self) -> dict:
        """Ajoute Radastra aux serveurs de Claude de bureau (B4) ; seulement avec un vrai coffre."""
        from radastra.connect import connect_desktop

        if self._real is None:
            return {"ok": False, **self.get_connection()}
        return connect_desktop(self._config_file())

    @staticmethod
    def _config_file() -> Path | None:
        from radastra.config import ConfigError, find_config_path

        try:
            return find_config_path()
        except ConfigError:
            return None

    def open_releases(self) -> dict:
        """Ouvre la page des versions dans le navigateur (E61), seulement au clic ; Radastra ne se connecte pas."""
        import webbrowser

        try:
            return {"ok": bool(webbrowser.open(RELEASES_URL))}
        except (OSError, webbrowser.Error):
            return {"ok": False}

    def save_note(self, path: str, body: str, version: str) -> dict:
        """Remplace le texte d'une note de la galaxie (E43) : la seule écriture de la fenêtre."""
        from radastra.ui.reader import save_note

        return save_note(self._config, path, body, version)


def cannot_start_key() -> str:
    """Message d'échec de la fenêtre selon le système : ce qui manque n'est pas le même (E10)."""
    if sys.platform == "win32":
        return "ui.cannot_start"  # moteur WebView2
    if sys.platform == "darwin":
        return "ui.cannot_start_mac"  # WebKit fait partie de macOS : rien à installer
    return "ui.cannot_start_linux"  # Qt (ou GTK) ne s'installe pas avec Radastra


def run_ui(config: Config | None, home: Path | None = None) -> int:
    """Ouvre la fenêtre et attend qu'on la ferme ; renvoie le code de sortie (E10).

    Sans configuration (`config` None), la fenêtre montre une copie du coffre
    d'exemple, rangée dans `home`, le dossier où la configuration est attendue (K9).
    """
    try:
        import webview
    except ImportError:
        print(t("ui.no_pywebview"), file=sys.stderr)
        return 1
    # E10 : pywebview écrit ses propres traces d'erreur (essais de GTK puis de Qt sous Linux) ;
    # la personne ne lit que notre message.
    logging.getLogger("pywebview").setLevel(logging.CRITICAL)
    try:
        bridge = Bridge(config, home)
    except OSError as error:  # copie de l'exemple impossible (disque plein, dossier étranger…)
        print(t("ui.example_failed", error=type(error).__name__), file=sys.stderr)
        return 1
    try:
        # E15 : hors mode privé, le navigateur de la fenêtre garde les réglages de
        # la page dans un dossier à côté de la configuration, jamais dans le coffre.
        storage = bridge._config.ui_storage
        try:
            # « screens » est une liste derrière un proxy qui se dit appelable : list() la lit.
            screens = list(webview.screens)
        except Exception:
            screens = []  # écrans illisibles : la fenêtre se centre
        window = webview.create_window(
            t("ui.title"),
            # Adresse file:// : un simple chemin ferait démarrer à pywebview un serveur web
            # local (port 42001), dont le cache gardait d'anciennes versions des scripts (E1).
            url=PAGE.as_uri(),
            js_api=bridge,
            background_color="#05060F",
            text_select=False,
            min_size=MIN_SIZE,
            **window_options(load_window_state(storage), screens),
        )
        bridge._window = window  # J1 : le sélecteur de dossiers s'ouvre sur cette fenêtre
        if window is not None and storage is not None:
            # E35 : à la fermeture, la place de la fenêtre est gardée pour le prochain lancement.
            window.events.closing += lambda: save_window_state(storage, read_window_state(window))
        webview.start(
            http_server=False,
            private_mode=storage is None,
            storage_path=str(storage) if storage else None,
        )
    except Exception as error:  # WebView2 absent, pythonnet cassé… : jamais de trace (E10)
        print(t(cannot_start_key(), error=type(error).__name__), file=sys.stderr)
        return 1
    return 0
