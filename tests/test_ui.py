"""Fenêtre galaxie : données, pont, fichiers de la page (section 22, E1 à E11)."""

import builtins
import importlib.util
import inspect
import json
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from radastra.config import Config
from radastra.i18n import set_language, t
from radastra.ui import app, graph

TODAY = date(2026, 12, 3)
WEB = app.WEB_DIR


@pytest.fixture(autouse=True)
def french():
    set_language("fr")


def write(root: Path, relative: str, body: str = "", extra: str = "", title: str | None = None) -> Path:
    path = root.joinpath(*relative.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    title = title or Path(relative).stem
    path.write_text(f"---\ntitle: \"{title}\"\nsummary: résumé de {Path(relative).stem}\n{extra}---\n{body}", encoding="utf-8")
    return path


@pytest.fixture
def root(tmp_path: Path) -> Path:
    vault_dir = tmp_path / "coffre"
    vault_dir.mkdir()
    return vault_dir


def config_for(root: Path, **settings) -> Config:
    return Config(vault_path=root.resolve(), **settings)


def by_id(data: dict) -> dict[str, dict]:
    return {node["id"]: node for node in data["nodes"]}


# --- E1, E3, E4 : étoiles et liens ---------------------------------------------------


def test_mode_local_tous_les_domaines(root: Path) -> None:
    """E1 : même avec des domaines limités (mode distant), la fenêtre montre tout."""
    write(root, "cuisine/Pain.md")
    write(root, "jardin/Bouture.md")
    data = graph.graph_data(config_for(root, visible_domains=frozenset({"cuisine"})), TODAY)
    assert set(by_id(data)) == {"cuisine/Pain.md", "jardin/Bouture.md"}


def test_liens_fusionnes_et_relations(root: Path) -> None:
    """E3 : un lien par paire, relations gardées ; un lien vers une note absente n'est pas dessiné."""
    write(root, "cuisine/Pain.md", "Voir [[Levain]] et encore [[Levain]], puis [[Fantôme]].", extra="related:\n  - \"[[Levain]]\"\n")
    write(root, "cuisine/Levain.md")
    data = graph.graph_data(config_for(root), TODAY)
    assert data["links"] == [{"source": "cuisine/Pain.md", "target": "cuisine/Levain.md", "relations": ["related"]}]
    nodes = by_id(data)
    assert nodes["cuisine/Pain.md"]["links"] == 1
    assert nodes["cuisine/Levain.md"]["links"] == 1


def test_jamais_le_texte_des_notes(root: Path) -> None:
    """E4 : les champs attendus, et le corps de la note n'apparaît nulle part."""
    write(root, "cuisine/Pain.md", "SECRET-DU-CORPS de la note", extra="type: fact\nupdated: 2026-11-30\nauthor: me\n")
    data = graph.graph_data(config_for(root), TODAY)
    node = by_id(data)["cuisine/Pain.md"]
    assert set(node) == {"id", "title", "domain", "summary", "type", "updated", "age", "author", "links", "stale", "color"}
    assert (node["title"], node["domain"], node["summary"]) == ("Pain", "cuisine", "résumé de Pain")
    assert (node["type"], node["updated"], node["author"]) == ("fact", "2026-11-30", "me")
    assert node["age"] == 3  # jours depuis la mise à jour (E22, thème réaliste)
    assert "SECRET-DU-CORPS" not in json.dumps(data, ensure_ascii=False)


# --- E5 : fraîcheur ----------------------------------------------------------------------


def test_peremption_suit_le_lint(root: Path) -> None:
    """E5 : même règle que H7 (stale_days, jamais decision ni notes système, pas de date = pas périmée)."""
    write(root, "cuisine/Vieille.md", extra="type: fact\nupdated: 2026-01-01\n")
    write(root, "cuisine/Recente.md", extra="type: fact\nupdated: 2026-11-01\n")
    write(root, "cuisine/Choix.md", extra="type: decision\nupdated: 2020-01-01\n")
    write(root, "cuisine/SansDate.md", extra="type: fact\n")
    write(root, "_systeme/reveil.md", extra="type: fact\nupdated: 2020-01-01\n")
    nodes = by_id(graph.graph_data(config_for(root), TODAY))
    stale = {path for path, node in nodes.items() if node["stale"]}
    assert stale == {"cuisine/Vieille.md"}
    # Seuil réglable : à 400 jours, plus rien n'est périmé.
    nodes = by_id(graph.graph_data(config_for(root, stale_days=400), TODAY))
    assert not any(node["stale"] for node in nodes.values())


# --- E6 : couleurs -----------------------------------------------------------------------


def test_couleurs_stables_par_ordre_alphabetique(root: Path) -> None:
    """E6 : couleur tirée de la palette dans l'ordre alphabétique, indépendante de l'ordre de création."""
    for domain in ("voyages", "cuisine", "Élevage", "jardin"):
        write(root, f"{domain}/Note {domain}.md")
    data = graph.graph_data(config_for(root), TODAY)
    assert data["domains"] == [
        {"id": "cuisine", "color": graph.PALETTE[0]},
        {"id": "Élevage", "color": graph.PALETTE[1]},
        {"id": "jardin", "color": graph.PALETTE[2]},
        {"id": "voyages", "color": graph.PALETTE[3]},
    ]
    assert by_id(data)["jardin/Note jardin.md"]["color"] == graph.PALETTE[2]


def test_palette_reboucle() -> None:
    """E6 : au-delà de huit domaines, la palette recommence ; le nom reste écrit dans la légende."""
    colors = graph.domain_colors([f"d{i:02d}" for i in range(10)])
    assert colors["d08"] == graph.PALETTE[0]
    assert len(set(graph.PALETTE)) == len(graph.PALETTE) == 8


# --- E11 : textes ------------------------------------------------------------------------


def test_textes_traduits(root: Path) -> None:
    """E11 : chaque texte de la page existe dans les deux langues et arrive par get_graph()."""
    data = graph.graph_data(config_for(root), TODAY)
    assert set(data["texts"]) == set(graph.TEXT_KEYS)
    from radastra.i18n import LOCALES_DIR as locales

    for language in ("fr", "en"):
        keys = json.loads((locales / f"{language}.json").read_text(encoding="utf-8"))
        for key in graph.TEXT_KEYS:
            assert keys.get(f"ui.{key}"), (language, key)
    assert data["texts"]["calm"] == t("ui.calm")


def test_textes_utilises_par_la_page() -> None:
    """E11 : chaque texte que galaxy.js affiche fait partie de ceux que get_graph() envoie."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    used = set(re.findall(r"\btexts\.(\w+)", galaxy + (WEB / "inbox.js").read_text(encoding="utf-8")))
    assert used, "aucun texte trouvé : le motif de recherche ne correspond plus"
    assert used <= set(graph.TEXT_KEYS), used - set(graph.TEXT_KEYS)


# --- E2 : le pont --------------------------------------------------------------------------


def test_pont_cinq_fonctions(root: Path) -> None:
    """E2 : pywebview expose toutes les méthodes publiques ; il y en a dix-huit (E43, E62, K10, K12, J1, V1, C1, B1)."""
    public = [name for name, _ in inspect.getmembers(app.Bridge, callable) if not name.startswith("_")]
    assert public == ["choose_vault", "confirm_vault", "connect_claude", "get_connection", "get_graph", "get_inbox", "get_note", "get_reads",
                      "keep_proposal", "open_config_folder", "open_example", "open_real", "open_releases", "paste_proposals",
                      "refuse_proposal", "reset_example", "save_note", "search_notes"]
    assert list(inspect.signature(app.Bridge.paste_proposals).parameters) == ["self", "text"]  # C1
    assert list(inspect.signature(app.Bridge.keep_proposal).parameters) == [
        "self", "file", "domain", "new_domain", "correction", "confirmed"]  # V9, V12
    assert list(inspect.signature(app.Bridge.refuse_proposal).parameters) == ["self", "file"]
    assert list(inspect.signature(app.Bridge.confirm_vault).parameters) == ["self", "starter"]
    for name in ("choose_vault", "open_config_folder", "open_example", "open_real", "open_releases", "reset_example"):
        assert list(inspect.signature(getattr(app.Bridge, name)).parameters) == ["self"]
    assert list(inspect.signature(app.Bridge.save_note).parameters) == ["self", "path", "body", "version"]
    assert list(inspect.signature(app.Bridge.get_note).parameters) == ["self", "path"]
    assert list(inspect.signature(app.Bridge.get_graph).parameters) == ["self"]
    assert list(inspect.signature(app.Bridge.get_inbox).parameters) == ["self"]
    assert list(inspect.signature(app.Bridge.get_reads).parameters) == ["self"]
    bridge = app.Bridge(config_for(root))
    assert [name for name in vars(bridge) if not name.startswith("_")] == []


# --- E7, E9 : fichiers de la page ----------------------------------------------------------


def our_web_files() -> list[Path]:
    """Nos fichiers de texte : tout sauf la bibliothèque recopiée (vendor/) et la vidéo d'ouverture (E60)."""
    return [p for p in WEB.rglob("*")
            if p.is_file() and p.suffix != ".webm" and "vendor" not in p.relative_to(WEB).parts]


def test_rien_depuis_internet() -> None:
    """E9 : aucune adresse http(s) chargée par nos fichiers, et la CSP l'interdit."""
    for path in our_web_files():
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"""(src|href)\s*=\s*["']?\s*(https?:)?//""", text, re.I), path.name
        assert not re.search(r"""(fetch|import)\s*\(\s*["']https?:""", text, re.I), path.name
        assert "@import" not in text, path.name
    index_html = (WEB / "index.html").read_text(encoding="utf-8")
    csp = re.search(r'http-equiv="Content-Security-Policy"\s+content="([^"]+)"', index_html)
    assert csp, "CSP absente"
    rules = dict(rule.strip().split(" ", 1) for rule in csp.group(1).split(";") if rule.strip())
    assert rules["default-src"] == "'none'"
    assert rules["connect-src"] == "'none'"
    for directive in ("script-src", "style-src", "img-src"):
        assert "http" not in rules[directive] and "*" not in rules[directive], directive
    assert rules["media-src"] == "'self' file:"  # vidéo d'ouverture (E60), locale seulement
    # eval permis pour pywebview sous macOS, mais jamais de script en ligne.
    assert rules["script-src"] == "'self' file: 'unsafe-eval'"


def test_nos_scripts_sans_eval() -> None:
    """E9 : la CSP permet eval pour pywebview ; nos scripts, eux, n'évaluent jamais de texte."""
    for path in our_web_files():
        if path.suffix != ".js":
            continue
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"(?<![\w.])eval\s*\(", text), path.name
        assert not re.search(r"new\s+Function\s*\(", text), path.name
        assert not re.search(r"set(Timeout|Interval)\s*\(\s*[\"'`]", text), path.name


def test_scripts_charges_sont_locaux() -> None:
    """E9 : la page charge exactement la bibliothèque recopiée, le pont et la galaxie."""
    index_html = (WEB / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r'<script src="([^"]+)"', index_html)
    assert scripts == [
        "opening.js", "vendor/3d-force-graph.min.js", "vendor/three.core.js", "vendor/three-bloom.js",
        "themes.js", "bridge.js", "dates.js", "help.js", "session.js", "tour.js", "inbox.js", "reads.js", "reader.js",
        "search.js", "connect.js", "galaxy.js",
    ]
    for script in scripts:
        assert (WEB / script).is_file()


def test_texte_jamais_comme_du_html() -> None:
    """E7 : nos scripts n'insèrent jamais de HTML (innerHTML, outerHTML, insertAdjacentHTML, document.write)."""
    for path in WEB.glob("*.js"):
        text = path.read_text(encoding="utf-8")
        for danger in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            assert danger not in text, (path.name, danger)
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "textContent" in galaxy
    assert ".nodeLabel(function () { return \"\"; })" in galaxy  # l'info-bulle HTML de la bibliothèque est coupée


def test_mode_calme_et_reduction_des_animations() -> None:
    """E8 : le mode calme existe et suit prefers-reduced-motion au démarrage."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "prefers-reduced-motion: reduce" in galaxy
    assert "if (graph && !calm && !flying && !touring) {" in galaxy  # calme = pas de rotation
    # Gardé d'un lancement à l'autre, sauf s'il vient de la demande du système.
    assert 'var calm = !!reduceMotion || load("calm", "false") === "true";' in galaxy
    assert 'if (!reduceMotion) save("calm", calm);' in galaxy
    # Les vols ne dépendent que de la demande du système, jamais du bouton calme.
    assert "function flight(ms) { return reduceMotion ? 0 : ms; }" in galaxy
    assert "calm ? 0" not in galaxy


# --- E10 : démarrage impossible ----------------------------------------------------------


def test_pywebview_absent(root: Path, monkeypatch, capsys) -> None:
    """E10 : message traduit sur la sortie d'erreur, code 1, aucune trace."""
    real_import = builtins.__import__

    def refuse(name, *args, **kwargs):
        if name == "webview":
            raise ImportError("no webview")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", refuse)
    assert app.run_ui(config_for(root)) == 1
    err = capsys.readouterr().err
    assert err.strip() == t("ui.no_pywebview")
    assert "Traceback" not in err


def test_moteur_introuvable(root: Path, monkeypatch, capsys) -> None:
    """E10 : WebView2 absent (exception au démarrage) : message traduit, code 1."""
    import webview

    def broken(*args, **kwargs):
        raise RuntimeError("WebView2 introuvable")

    monkeypatch.setattr(webview, "create_window", broken)
    assert app.run_ui(config_for(root)) == 1
    err = capsys.readouterr().err
    assert err.strip() == t(app.cannot_start_key(), error="RuntimeError")
    assert "Traceback" not in err


@pytest.mark.parametrize(("platform", "key", "hint"), [
    ("win32", "ui.cannot_start", "WebView2"),
    ("darwin", "ui.cannot_start_mac", ""),
    ("linux", "ui.cannot_start_linux", 'pywebview[qt]'),
])
def test_moteur_introuvable_selon_le_systeme(platform: str, key: str, hint: str, monkeypatch) -> None:
    """E10 : le message dit ce qui manque sur ce système, jamais WebView2 hors de Windows."""
    monkeypatch.setattr(sys, "platform", platform)
    assert app.cannot_start_key() == key
    message = t(key, error="RuntimeError")
    assert hint in message
    if platform != "win32":
        assert "WebView2" not in message


def test_traces_de_pywebview_masquees(root: Path, monkeypatch, capsys) -> None:
    """E10 : les traces d'erreur que pywebview écrit lui-même (essais GTK et Qt) ne s'affichent pas."""
    import logging

    import webview

    def broken(*args, **kwargs):
        logging.getLogger("pywebview").exception("GTK cannot be loaded")
        raise RuntimeError("aucun moteur")

    monkeypatch.setattr(webview, "create_window", broken)
    assert app.run_ui(config_for(root)) == 1
    err = capsys.readouterr().err
    assert "GTK" not in err and "Traceback" not in err


def test_aucun_serveur_http(root: Path, monkeypatch) -> None:
    """E1 : la page est ouverte par une adresse file:// et pywebview démarre sans serveur HTTP."""
    import webview
    from webview.util import needs_server

    calls = {}
    monkeypatch.setattr(webview, "create_window", lambda *a, **k: calls.setdefault("window", k))
    monkeypatch.setattr(webview, "start", lambda *a, **k: calls.setdefault("start", k))
    assert app.run_ui(config_for(root)) == 0
    assert calls["window"]["url"] == app.PAGE.as_uri()
    # Un chemin nu passe pour « local » chez pywebview, qui lance alors son propre serveur web
    assert not needs_server([calls["window"]["url"]])
    assert isinstance(calls["window"]["js_api"], app.Bridge)
    assert calls["start"].get("http_server") is False
    assert calls["start"].get("private_mode") is True  # sans dossier de réglages : fenêtre privée


# --- E12, E13 : caméra et lumière ----------------------------------------------------------


def test_clic_centre_provisoire() -> None:
    """E12 : clic = étoile pivot de la rotation ; second clic ou clic dans le vide = retour au centre."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert ".onNodeClick(function (node) { focusOn(nearestStar(node)); })" in galaxy  # E59 : l'étoile visée, jamais l'événement
    assert ".onBackgroundClick(" in galaxy
    assert "if (focused === node)" in galaxy  # second clic sur la même étoile
    assert "var star = focused;" in galaxy
    # La caméra suit la place de l'étoile choisie (pas l'étoile tirée au clic-molette).
    assert "var place = focused ? targetOf(focused.id, focused.domain) : domainFocus ? domainPlace(domainFocus.id) : null;" in galaxy
    assert "if (place && focusMark && !flying) {" in galaxy
    assert "controls.target.set(controls.target.x + dx, controls.target.y + dy, controls.target.z + dz);" in galaxy


def test_lumiere_facultative_et_sans_souris() -> None:
    """E13 : halos et fond étoilé seulement si Three.js est là ; ils ne captent pas la souris."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert 'var light = typeof window.THREE !== "undefined";' in galaxy
    # Lumières des étoiles, poussière, voiles de brouillard, lueur du bulbe, dôme du ciel, étoiles lointaines.
    assert galaxy.count("raycast = function () {}") == 7  # + repère de sélection (E34)
    assert "opacity: node.stale ? 0.12 : 0.4," in galaxy  # halo pâli pour une note périmée
    # Étoiles lumineuses : la boule de la bibliothèque n'est plus dessinée mais capte la souris.
    assert ".nodeOpacity(light ? 0 : 0.95)" in galaxy
    assert "if (sphere && sphere.material && sphere.material.visible) sphere.material.visible = false;" in galaxy
    assert "if (node.links >= SPIKE_MIN_LINKS) {" in galaxy and "var SPIKE_MIN_LINKS = 3;" in galaxy
    # La poignée de débogage n'existe que sur la page de démonstration.
    assert "if (window.RADASTRA_DEMO) window.RADASTRA_DEBUG" in galaxy


def load_vendor_three():
    path = Path(__file__).resolve().parents[1] / "scripts" / "vendor_three.py"
    spec = importlib.util.spec_from_file_location("vendor_three", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_conversion_three_ne_change_que_l_export() -> None:
    """E9 : seule la ligne export finale change ; tout format inattendu est refusé sans rien écrire."""
    convert = load_vendor_three().convert
    source = "const REVISION = '187';\nclass Sprite {}\nexport { REVISION, Sprite };\n"
    out = convert(source)
    assert "const REVISION = '187';\nclass Sprite {}\n" in out
    assert "window.THREE = Object.freeze({ REVISION, Sprite });" in out
    assert "export" not in out.split("\n", 2)[2]  # plus aucun export après l'en-tête
    for bad in (
        "import { a } from './x.js';\nexport { a };\n",
        "export { a };\nconst b = 1;\n",
        "export { a };\nexport { b };\n",
    ):
        with pytest.raises(SystemExit):
            convert(bad)


def test_copie_three_conforme() -> None:
    """E9 : la copie livrée est bien une conversion de Three.js r187, chargée comme script classique."""
    vendored = (WEB / "vendor" / "three.core.js").read_text(encoding="utf-8")
    assert vendored.startswith("// Three.js r187 ")
    assert "\nexport " not in vendored and "\nimport " not in vendored
    assert vendored.rstrip().endswith("})();")


def test_espacement_des_amas() -> None:
    """E14 : curseur borné, appliqué aux centres des amas et aux liens, puis recadrage."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "var SPACING_MIN = 1, SPACING_MAX = 3, SPACING_DEFAULT = 1.6;" in galaxy
    # Constantes déclarées avant leur première utilisation (sinon : undefined, positions NaN).
    assert galaxy.index("var SPACING_MIN") < galaxy.index("var spacing = clampSpacing(")
    assert "return Math.min(SPACING_MAX, Math.max(SPACING_MIN, number));" in galaxy
    assert "if (!isFinite(number)) return SPACING_DEFAULT;" in galaxy
    assert "return rotate({ x: center.x * spacing + local.x, y: center.y * spacing + local.y, z: center.z * spacing + local.z }," in galaxy
    assert "return { x: (t.x * c + t.z * s) * spacing, y: 0, z: (t.z * c - t.x * s) * spacing };" in galaxy
    assert "return 28 * Math.sqrt(spacing);" in galaxy
    assert "if (!focused && !domainFocus) framed = false;" in galaxy
    for page in ("index.html", "demo.html"):
        assert '<input id="spacing" type="range">' in (WEB / page).read_text(encoding="utf-8")


# --- E15 à E17 : réglages retenus, ciel immobile, vue à plat ------------------------------


def test_reglages_retenus_a_cote_de_la_configuration(tmp_path: Path, root: Path, monkeypatch) -> None:
    """E15 : fenêtre non privée, données du navigateur dans « fenetre » à côté de config.toml."""
    import webview

    from radastra.config import load_config

    config_path = tmp_path / "config.toml"
    config_path.write_text(f'[vault]\npath = "{root.as_posix()}"\n', encoding="utf-8")
    config = load_config(config_path)
    assert config.ui_storage == tmp_path / "fenetre"
    assert root.resolve() not in config.ui_storage.resolve().parents  # jamais dans le coffre
    calls = {}
    monkeypatch.setattr(webview, "create_window", lambda *a, **k: None)
    monkeypatch.setattr(webview, "start", lambda *a, **k: calls.setdefault("start", k))
    assert app.run_ui(config) == 0
    assert calls["start"]["private_mode"] is False
    assert calls["start"]["storage_path"] == str(tmp_path / "fenetre")
    assert calls["start"]["http_server"] is False


def test_reglages_de_la_page() -> None:
    """E15 à E17 : trois réglages lus et gardés ; ciel immobile coché par défaut, vue à plat non."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert 'var skyFixed = load("skyFixed", "true") !== "false";' in galaxy
    assert 'var flat = load("flat", "false") === "true";' in galaxy
    for key in ("spacing", "speedFlat", "speed3d", "skyFixed", "flat"):
        assert f'save("{key}", ' in galaxy, key
    for page in ("index.html", "demo.html"):
        html = (WEB / page).read_text(encoding="utf-8")
        assert '<input id="sky-fixed" type="checkbox">' in html
        assert '<input id="flat" type="checkbox">' in html
        assert '<div id="settings" class="panel settings" hidden>' in html
    css = (WEB / "style.css").read_text(encoding="utf-8")
    assert ".settings[hidden] { display: none; }" in css  # sinon le panneau resterait ouvert


def test_ciel_immobile() -> None:
    """E16 : le ciel suit la caméra ; coché, il ne tourne pas ; décoché, il tourne avec la galaxie."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "sky.position.copy(graph.camera().position);" in galaxy
    assert "sky.quaternion.setFromAxisAngle(skyTurn, skyFixed ? 0 : spinAngle * (flat ? 1 : ORBIT_RATIO));" in galaxy


def test_vue_a_plat() -> None:
    """E17 : étoiles tenues sur le plan, amas en cercle, retour au plan après un glisser."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "if (flat) n.fy = 0;" in galaxy and "else delete n.fy;" in galaxy
    assert "if (flat) {\n      computeSpiral();" in galaxy
    assert ".onNodeDragEnd(function (node) {\n        if (flat) node.fy = 0;" in galaxy
    assert "var FLAT_ELEVATION = 50 * Math.PI / 180;" in galaxy


def test_vitesse_de_rotation() -> None:
    """E18 : curseur de 5 % à 100 % de la vitesse d'origine (le maximum), 40 % par défaut."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "var SPIN_MAX_FLAT = 0.0024, SPIN_MAX_3D = 0.0006;" in galaxy  # double à plat, moitié en 3D
    assert "var SPEED_MIN = 0.05, SPEED_MAX = 1, SPEED_DEFAULT = 0.4;" in galaxy
    assert galaxy.index("var SPEED_MIN") < galaxy.index("var speedFlat = clampSpeed(")
    assert "return Math.min(SPEED_MAX, Math.max(SPEED_MIN, number));" in galaxy
    assert "spinAngle += (flat ? SPIN_MAX_FLAT : SPIN_MAX_3D) * currentSpeed() * (elapsed / 16.7);" in galaxy  # en temps, pas en images
    # Une vitesse par vue, chacune gardée sous sa clé ; l'ancienne clé commune sert de départ.
    assert 'var speedFlat = clampSpeed(load("speedFlat", load("speed", SPEED_DEFAULT)));' in galaxy
    assert 'var speed3d = clampSpeed(load("speed3d", load("speed", SPEED_DEFAULT)));' in galaxy
    assert "function currentSpeed() { return flat ? speedFlat : speed3d; }" in galaxy
    assert 'if (flat) { speedFlat = value2; save("speedFlat", speedFlat); }' in galaxy
    assert 'else { speed3d = value2; save("speed3d", speed3d); }' in galaxy
    assert 'save("flat", flat);\n    document.getElementById("speed").value = String(currentSpeed());' in galaxy
    assert "range.value = String(currentSpeed());" in galaxy
    assert "Math.min(now - lastFrame, 100)" in galaxy  # pas de bond après une pause
    for page in ("index.html", "demo.html"):
        assert '<input id="speed" type="range">' in (WEB / page).read_text(encoding="utf-8")


def test_nebuleuses_discretes() -> None:
    """E13 : touches petites et sombres, jamais plus claires que l'ancien fond (13, 18, 52)."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    tones = re.search(r"var tones = (\[\[.*?\]\]);", galaxy)
    assert tones
    for tone in json.loads(tones.group(1)):
        assert all(value <= limit for value, limit in zip(tone, (13, 18, 52))), tone
    assert "var r = 12 + random() * 42," in galaxy  # rayon de 12 à 54 pixels de l'image
    assert 'globalCompositeOperation = "lighter"' not in galaxy  # pas d'addition des nuages


# --- E19, E20 : cœur de la galaxie, sens de la rotation -----------------------------------


def test_coeur_de_la_galaxie() -> None:
    """E19 : pivot par défaut = étoile qui relie le plus de domaines ; jamais un point vide ni NaN."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "if (domainOf[a] !== domainOf[b]) { bridges[a] += 1; bridges[b] += 1; }" in galaxy
    assert "if (bridges[n.id] !== bridges[best.id]) return bridges[n.id] > bridges[best.id] ? n : best;" in galaxy
    assert "return n.links > best.links ? n : best;" in galaxy
    assert "if (!star || !isFinite(star.x) || !isFinite(star.y) || !isFinite(star.z)) return { x: 0, y: 0, z: 0 };" in galaxy
    assert "focused || hub" not in galaxy  # le centre ne suit pas le cœur tiré au clic-molette
    assert "bulgeGlow.position.set(0, 0, 0);" in galaxy
    assert "zoomToFit" not in galaxy  # le cadrage vise le cœur, pas le milieu de la boîte englobante
    assert "var distance = (reach / Math.sin(Math.min(half, halfWide))) * 1.08 + 20;" in galaxy


def test_sens_de_la_rotation() -> None:
    """E20 : la galaxie tourne, jamais la caméra ; chaque petite galaxie sur son axe et autour du centre."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "var spinAngle = 0, ORBIT_RATIO = 0.5;" in galaxy
    # La caméra n'est plus tournée par la boucle d'animation.
    assert "spinAxis" not in galaxy and "graph.cameraPosition({ x: p.x + offset.x" not in galaxy
    # Places : le disque autour de y à plat ; en 3D, sur l'axe de la petite galaxie puis autour de la centrale.
    assert "var c = Math.cos(a), s = Math.sin(a); // le disque tourne autour de son axe (y)" in galaxy
    assert "var local = mini ? rotate(o, mini.axis, a) : o;" in galaxy
    assert "orbitAxis, a * ORBIT_RATIO);" in galaxy
    assert "if (hub && d.id === hub.domain) orbitAxis = axis;" in galaxy
    # Les étoiles sont emportées avec leur place, sans retard.
    assert "var before = targetOf(n.id, n.domain, tickAngle);" in galaxy
    assert "n.x += c.x - before.x;" in galaxy and "tickAngle = spinAngle;" in galaxy
    # La poussière tourne de même.
    assert "dust.rotation.set(0, spinAngle, 0);" in galaxy
    assert "group.quaternion.setFromAxisAngle(new THREE.Vector3(mini.axis.x, mini.axis.y, mini.axis.z), spinAngle)" in galaxy
    assert ".premultiply(orbitTurn);" in galaxy
    # Le calcul ne s'arrête jamais (la bibliothèque ne redessine que pendant le calcul).
    assert "graph.cooldownTicks(Infinity).cooldownTime(Infinity).d3AlphaMin(0);" in galaxy
    assert "if (lastAlpha < SETTLED_ALPHA) settled();" in galaxy


def test_retour_en_douceur_apres_un_glisser() -> None:
    """E21 : vitesse limitée après un lâcher, limite qui s'élargit sans saut, forces qui durent."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "var RELEASE_MS = 4000, RELEASE_MAX_STEP = 1.2;" in galaxy
    assert "var limit = progress < 1 ? RELEASE_MAX_STEP * (1 + 12 * progress * progress) : Infinity;" in galaxy
    assert "if (v > limit) {" in galaxy
    assert "releasedAt = performance.now(); // retour en douceur (E21)" in galaxy
    assert "graph.d3AlphaDecay(RELEASE_FADE);" in galaxy
    assert "graph.d3AlphaDecay(NORMAL_FADE);" in galaxy
    assert "releasing = true;" in galaxy and "if (releasing) {" in galaxy
    # La limite agit dans la force des amas, déclarée après les liens : elle voit la vitesse totale.
    assert galaxy.index('graph.d3Force("cluster", clusterForce());') > galaxy.index(".graphData({ nodes: data.nodes, links: data.links });")


# --- E17 : spirale, E22 à E25 : couleurs, nébuleuses, comètes, notes de Claude --------------


def test_vue_a_plat_en_spirale() -> None:
    """E17 : bulbe du domaine du cœur, un bras par autre domaine, liens à la mesure des places."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "hub = findHub(); // avant les places" in galaxy
    assert galaxy.index("hub = findHub(); // avant les places") < galaxy.index("    computeCenters();\n    applyFlat();\n    twinklers")
    assert "var core = hub ? hub.domain : null;" in galaxy
    assert "bulge.splice(bulge.indexOf(hub), 1); bulge.unshift(hub);" in galaxy  # le cœur au centre
    assert "var angle = (2 * Math.PI * k) / arms.length + SPIRAL_TWIST * t;" in galaxy
    assert "var random = seeded(23);" in galaxy  # même forme à chaque lancement
    assert "var c = targetOf(n.id, n.domain);" in galaxy
    assert "var k = 0.25 * alpha;" in galaxy
    assert "if (a && b) return Math.max(10, Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z));" in galaxy
    assert galaxy.count('graph.d3Force("link").distance(linkDistance);') == 2
    assert "function linkOpacity() { return LINK_MIN; }" in galaxy
    assert "if (spiral) buildSpiralDust();" in galaxy  # grande spirale seulement à plat
    # Brouillard des bras : un matériau par bras, de la couleur du domaine, placé sur la courbe du bras.
    assert "var ARM_FOG_OPACITY = 0.06, ARM_FOG_PUFFS = 18;" in galaxy
    assert 'map: cloud(), color: domainColors[d] || "#8fa2ff", transparent: true, opacity: ARM_FOG_OPACITY,' in galaxy
    assert "dust.add(fogPuff(material, radius * Math.cos(angle), 0, radius * Math.sin(angle), 22 + 40 * t));" in galaxy
    assert "if (c.isPoints) c.geometry.dispose();" in galaxy  # jamais la géométrie partagée des sprites


def test_themes_de_couleurs() -> None:
    """E22 : trois thèmes, réaliste par défaut, couleurs personnalisées gardées et vérifiées."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert 'var theme = load("theme", "realistic");' in galaxy
    assert 'if (Themes.THEMES.indexOf(theme) < 0) theme = "realistic";' in galaxy
    assert "if (Themes.validHex(stored[key])) colors[key] = stored[key];" in galaxy
    assert "var colors = Object.create(null);" in galaxy  # « __proto__ » reste une simple clé
    assert "Object.fromEntries(" in galaxy
    for key in ("theme", "colors", "comets", "twinkle"):
        assert f'save("{key}", ' in galaxy, key
    assert "return Themes.starColor(theme, node, domainHex(node));" in galaxy
    assert 'if (theme === "realistic") {' in galaxy  # dégradé de fraîcheur dans la légende
    for page in ("index.html", "demo.html"):
        html = (WEB / page).read_text(encoding="utf-8")
        assert '<select id="theme"></select>' in html
        assert '<div id="custom-colors" class="custom-colors" hidden></div>' in html
        assert '<button id="colors-reset" type="button" hidden></button>' in html


def run_themes(expression: str):
    """Exécute themes.js avec Node et renvoie la valeur de l'expression (JSON)."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node absent : themes.js n'est vérifié que par lecture")
    script = (
        "global.window = {};\n"
        + (WEB / "themes.js").read_text(encoding="utf-8")
        + "\nconst T = window.RadastraThemes;\nprocess.stdout.write(JSON.stringify(" + expression + "));\n"
    )
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True, encoding="utf-8")
    return json.loads(result.stdout)


def test_couleur_selon_l_age() -> None:
    """E22 : repères exacts, échelle logarithmique entre eux, sans date = blanc-jaune."""
    ramp = run_themes("T.AGE_RAMP.map(s => [s[0], T.ageColor(s[0])])")
    assert [day for day, _ in ramp] == [0, 14, 45, 90, 180, 365, 730]
    assert run_themes("T.AGE_RAMP.every(s => T.ageColor(s[0]) === s[1])") is True
    assert run_themes("[T.ageColor(null), T.ageColor(undefined), T.ageColor(5000), T.ageColor(-3)]") == [
        "#fff4ea", "#fff4ea", "#ffb46b", "#9bb0ff",
    ]
    # Logarithmique : à 3 jours on a déjà fait plus de la moitié du chemin vers 14 jours.
    assert run_themes("T.ageColor(3) !== T.mix('#9bb0ff', '#aabfff', 3 / 14)") is True


def test_couleur_des_domaines_selon_le_theme() -> None:
    """E22 : réaliste = teinte de nébuleuse, contrasté = Okabe-Ito, personnalisé = choix valide."""
    assert run_themes("T.domainColor('realistic', 'x', 9, '#E69F00', {})") == run_themes("T.soften(T.NEBULA[1], 0.35)")
    assert run_themes("T.domainColor('contrast', 'x', 0, '#E69F00', {x: '#123456'})") == run_themes("T.soften('#E69F00', 0.35)")
    assert run_themes("T.SOFTEN") == 0.35
    # Adoucir rapproche du gris de même luminosité : orange Okabe-Ito → plus terne, même ordre des canaux.
    assert run_themes("T.soften('#E69F00', 0.35)") == "#cea039"
    assert run_themes("T.soften('#808080', 0.35)") == "#808080"  # un gris ne change pas
    assert run_themes("T.domainColor('contrast', 'x', 0, 'nope', {})") == "nope"  # invalide : laissé tel quel
    assert run_themes("T.domainColor('custom', 'x', 0, '#E69F00', {x: '#123456'})") == "#123456"
    assert run_themes("T.domainColor('custom', 'x', 0, '#E69F00', {x: 'red; background:url(x)'})") == "#cea039"  # choix invalide : couleur contrastée (adoucie)
    for almost in ("#12345", "#1234567", "#12345g", "#123456; color:red"):
        assert run_themes(f"T.validHex('{almost}')") is False, almost
    assert run_themes("T.starColor('realistic', {age: 0}, '#123456')") == "#9bb0ff"
    assert run_themes("T.starColor('contrast', {age: 0}, '#123456')") == "#123456"


def test_nebuleuses_des_domaines() -> None:
    """E23 : un voile pâle de la couleur du domaine par étoile, qui pâlit quand on s'approche."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "var hex = domainHex(node);" in galaxy
    assert "var NEBULA_OPACITY = 0.045, NEBULA_SIZE = 110;" in galaxy
    assert "lum(nebulaMaterials[key], NEBULA_OPACITY * fade);" in galaxy
    assert "var fade = Math.min(1, Math.max(0, (away - 120) / 300));" in galaxy


def test_cometes() -> None:
    """E24 : une comète par lien, de la couleur de l'étoile de départ, arrêtée en mode calme."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "function moving() { return !calm && !reduceMotion; }" in galaxy
    assert "var on = comets && moving();" in galaxy
    assert "return typeof link.source === \"object\" ? starHex(link.source) : " in galaxy
    assert 'var comets = load("comets", "true") !== "false";' in galaxy
    # Vitesse propre à chaque lien : pas de départ groupé autour d'une étoile très reliée.
    assert ".linkDirectionalParticleSpeed(cometSpeed)" in galaxy
    assert 'return COMET_SPEED * cometPace * cometBrake * (0.6 + 0.8 * phaseOf(a + ">" + b) / (Math.PI * 2));' in galaxy  # E40
    # Le bouton calme recalcule les comètes.
    assert galaxy.index("function setCalm(") < galaxy.index("    refreshComets();\n  }", galaxy.index("function setCalm("))


def test_notes_de_claude_scintillent() -> None:
    """E25 : seules les notes d'auteur claude respirent, chacune à son rythme ; arrêt en mode calme."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert 'return n.author === "claude";' in galaxy
    assert "var on = twinkle && moving();" in galaxy
    assert "Math.sin(now * 0.0025 + n.__phase)" in galaxy
    assert "n.__phase = phaseOf(n.id);" in galaxy
    assert "if (twinkle && claudeStars().length) {" in galaxy and "legend.appendChild(el(\"div\", \"note\", texts.legend_claude))" in galaxy


def test_nouveaux_reglages_traduits() -> None:
    """E11, E22 à E25 : chaque nouveau texte existe en français et en anglais."""
    for key in ("theme", "theme_realistic", "theme_contrast", "theme_custom", "colors_reset",
                "comets", "twinkle", "legend_claude", "fresh", "old", "star_color"):
        assert key in graph.TEXT_KEYS, key
        set_language("fr")
        french_text = t(f"ui.{key}")
        set_language("en")
        assert t(f"ui.{key}") and french_text and t(f"ui.{key}") != f"ui.{key}", key
    set_language("fr")


# --- E26 à E30 : petites galaxies, profondeur, filaments, ouverture, éblouissement ---------


def test_petites_galaxies_en_3d() -> None:
    """E26 : une petite galaxie spirale par domaine, celle du cœur au centre, poussière sur ses étoiles."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "if (core !== null) centers[core] = { x: 0, y: 0, z: 0 };" in galaxy
    assert "var around = data.domains.filter(function (d) { return d.id !== core; });" in galaxy
    assert "var random = seeded(41);" in galaxy  # même inclinaison à chaque lancement
    assert "var angle = turn + (i % 2) * Math.PI + MINI_TWIST * t + (random() - 0.5) * 0.15;" in galaxy
    assert "offsets[n.id] = miniPoint(mini, local.a, local.b, 0);" in galaxy
    # La poussière suit le centre de son domaine × écart, comme les étoiles.
    assert "var at = rotate({ x: c.x * spacing, y: c.y * spacing, z: c.z * spacing }, orbitAxis, spinAngle * ORBIT_RATIO);" in galaxy
    # Voiles plus légers ; de près, poussière et cœur lumineux pâlissent.
    assert "var MINI_GLOW_OPACITY = 0.22, MINI_FOG_OPACITY = 0.05, DUST_OPACITY = 0.85, MINI_NEAR_FADE = 0.35;" in galaxy
    assert "var dim = Math.min(1, Math.max(MINI_NEAR_FADE, (near - mini.size * 0.5) / (mini.size * 2.5)));" in galaxy
    assert "lum(group.userData.points, DUST_OPACITY * dim);" in galaxy
    # Sans la force de centrage, les étoiles restent sur leurs places et sur la poussière.
    assert 'graph.d3Force("center", null);' in galaxy


def test_brouillard_de_profondeur() -> None:
    """E27 : brouillard noir dont la densité suit le recul ; le ciel n'y est jamais."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "graph.scene().fog = new THREE.FogExp2(0x000000, 0.001);" in galaxy
    assert "if (fog) fog.density = FOG_STRENGTH / Math.max(away, 50) / brightness();" in galaxy
    assert "depthWrite: false, fog: false })" in galaxy  # dôme du ciel
    assert "fog: false, // le ciel est" in galaxy  # étoiles lointaines


def test_liens_en_filaments_courbes() -> None:
    """E28 : liens courbes, chacun dans son plan en 3D, dans le plan du disque à plat."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert ".linkCurvature(LINK_CURVE)" in galaxy and "var LINK_CURVE = 0.4;" in galaxy
    assert "if (flat) return 0;" in galaxy
    assert 'return phaseOf(a + "|" + b);' in galaxy
    assert "graph.linkCurveRotation(function (l) { return curveRotation(l); });" in galaxy


def test_ouverture_en_vol() -> None:
    """E29 : départ sept fois plus loin, plongée vers la vue d'ensemble, instantanée si le système le demande."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "var INTRO_MS = 3800, INTRO_FAR = 7;" in galaxy
    assert "var arrival = introFlight && !quiet ? flight(INTRO_MS) : 0;" in galaxy and "fly(view.position, p, arrival);" in galaxy
    assert "window.setTimeout(function () { pageReady(intro); }, 60);" in galaxy
    # Case « Ouverture en vol », cochée par défaut ; décochée : directement la vue d'ensemble.
    assert 'var introFlight = load("intro", "true") !== "false";' in galaxy
    assert "if (!introFlight || quiet) {" in galaxy and 'save("intro", introFlight);' in galaxy
    for page in ("index.html", "demo.html"):
        assert '<input id="intro" type="checkbox">' in (WEB / page).read_text(encoding="utf-8")
    assert "graph.warmupTicks(150);" in galaxy  # étoiles posées avant l'arrivée


def test_animation_du_logo() -> None:
    """E60 : case cochée par défaut, une fois par lancement, muette, jamais si le système veut moins d'animations."""
    opening = (WEB / "opening.js").read_text(encoding="utf-8")
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert 'var logoOpening = load("opening", "true") !== "false";' in galaxy
    assert 'save("opening", logoOpening);' in galaxy
    assert 'if (reduced || seen || stored("localStorage", KEY) === "false") return;' in opening
    assert 'var KEY = "radastra.opening"' in opening  # la même clé que save("opening") dans galaxy.js
    assert "video.muted = true;" in opening
    assert galaxy.count("pageReady();") == 3  # coffre vide, sans 3D, erreur : l'écran noir ne reste jamais
    for page in ("index.html", "demo.html"):
        assert '<input id="logo-opening" type="checkbox">' in (WEB / page).read_text(encoding="utf-8")
    video = WEB / "opening.webm"
    assert video.read_bytes()[:4] == b"\x1aE\xdf\xa3" and video.stat().st_size < 2_000_000
    assert "logo_opening" in graph.TEXT_KEYS


def test_eblouissement() -> None:
    """E30 : éblouissement coupé, sans case ; préparé au premier allumage, depuis la console de la démo."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "  var bloom = false;" in galaxy
    assert 'save("bloom"' not in galaxy and 'load("bloom"' not in galaxy
    assert "bloom = !!value;\n    if (bloom) setupBloom();\n    if (bloomPass) bloomPass.enabled = bloom;" in galaxy
    assert "if (bloomPass || !graph || !window.THREE || !window.THREE_BLOOM" in galaxy  # une seule fois, et sans effet absent
    assert "    bloomPass.enabled = bloom;\n    graph.postProcessingComposer().addPass(bloomPass);" in galaxy
    assert galaxy.count("setupBloom();") == 1  # pas au démarrage
    assert "bloom: setBloom," in galaxy and "if (window.RADASTRA_DEMO) window.RADASTRA_DEBUG" in galaxy
    for page in ("index.html", "demo.html"):
        assert 'id="bloom"' not in (WEB / page).read_text(encoding="utf-8")
    assert "bloom" not in graph.TEXT_KEYS


def test_liens_selon_la_distance() -> None:
    """E31 : liens presque invisibles de loin, plus nets de près ; un matériau par lien."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "var LINK_MIN = 0.03, LINK_MAX = 0.35, LINK_FAR = 1.5, LINK_NEAR = 0.3;" in galaxy
    assert "var t = (LINK_FAR * reach - distance) / ((LINK_FAR - LINK_NEAR) * reach);" in galaxy
    assert "return LINK_MIN + (LINK_MAX - LINK_MIN) * Math.min(1, Math.max(0, t));" in galaxy
    assert "reach = Math.max(reach, Math.hypot(n.x || 0, n.y || 0, n.z || 0));" in galaxy
    assert "var dx = (a.x + b.x) / 2 - cam.x, dy = (a.y + b.y) / 2 - cam.y, dz = (a.z + b.z) / 2 - cam.z;" in galaxy
    assert "lum(l.__fadeMaterial, linkFade(Math.hypot(dx, dy, dz), reach));" in galaxy
    assert "if (line.material !== l.__fadeMaterial) {" in galaxy and "l.__fadeMaterial = line.material.clone();" in galaxy
    assert "    fadeLinks(cam);\n" in galaxy  # à chaque image, même en mode calme
    # Les comètes ne suivent pas les liens (la bibliothèque leur donnerait 3 × LINK_MIN).
    assert "var COMET_OPACITY = 0.6;" in galaxy
    assert "if (l.__photonsObj) l.__photonsObj.children.forEach(function (c) { if (c.material) lum(c.material, COMET_OPACITY); });" in galaxy


def load_vendor_bloom():
    path = Path(__file__).resolve().parents[1] / "scripts" / "vendor_three_bloom.py"
    spec = importlib.util.spec_from_file_location("vendor_three_bloom", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BLOOM_SOURCES = {
    "CopyShader.js": "const CopyShader = {};\nexport { CopyShader };\n",
    "LuminosityHighPassShader.js": "import {\n\tColor\n} from 'three';\nconst LuminosityHighPassShader = {};\nexport { LuminosityHighPassShader };\n",
    "Pass.js": "import {\n\tMesh\n} from 'three';\nclass Pass {}\nclass FullScreenQuad {}\nexport { Pass, FullScreenQuad };\n",
    "UnrealBloomPass.js": "import {\n\tVector2\n} from 'three';\nimport { Pass, FullScreenQuad } from './Pass.js';\n"
    "import { CopyShader } from '../shaders/CopyShader.js';\nclass UnrealBloomPass extends Pass {}\nexport { UnrealBloomPass };\n",
}


def test_conversion_eblouissement_ne_change_que_import_et_export() -> None:
    """E9, E30 : imports lus dans window.THREE (noms vérifiés), un seul nom rendu visible."""
    module = load_vendor_bloom()
    out = module.convert(dict(BLOOM_SOURCES), {"Color", "Mesh", "Vector2"})
    assert "const { Color, Mesh, Vector2 } = window.THREE;" in out
    assert "window.THREE_BLOOM = Object.freeze({ UnrealBloomPass });" in out
    assert re.search(r"^\s*(import|export)[\s{]", out, re.M) is None
    assert "class UnrealBloomPass extends Pass {}" in out  # le reste est recopié tel quel
    with pytest.raises(SystemExit):
        module.convert(dict(BLOOM_SOURCES), {"Color", "Mesh"})  # Vector2 absent de three.core.js
    bad = dict(BLOOM_SOURCES)
    bad["Pass.js"] = "import { x } from 'https://exemple.test/x.js';\n" + bad["Pass.js"]
    with pytest.raises(SystemExit):
        module.convert(bad, {"Color", "Mesh", "Vector2", "x"})  # rien depuis Internet ni d'ailleurs


def test_copie_eblouissement_conforme() -> None:
    """E9 : le fichier livré a l'en-tête du script et ne lit que window.THREE."""
    text = (WEB / "vendor" / "three-bloom.js").read_text(encoding="utf-8")
    assert text.startswith("// Effet d'éblouissement de Three.js r187")
    assert "window.THREE_BLOOM = Object.freeze({ UnrealBloomPass });" in text
    assert re.search(r"^\s*(import|export)[\s{]", text, re.M) is None


def test_aigrettes_de_l_etoile_principale() -> None:
    """E13 : dans chaque domaine, les aigrettes des autres étoiles restent plus petites que celles de la principale."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "var SPIKE_LEAD = 7, SPIKE_OTHER = 4, SPIKE_SATELLITE = 0.45;" in galaxy
    assert "if (!lead || lead === node) return starRadius(node) * SPIKE_LEAD;" in galaxy
    assert "return Math.min(starRadius(node) * SPIKE_OTHER, starRadius(lead) * SPIKE_LEAD * SPIKE_SATELLITE);" in galaxy
    assert "node.__spikes = lightSprite(spikeMaterial(node), spikeSize(node), 1);" in galaxy
    # Même étoile principale que le centre de la petite galaxie : la plus reliée, puis le premier chemin.
    assert "if (!best || n.links > best.links || (n.links === best.links && n.id < best.id)) leads[n.domain] = n;" in galaxy
    assert galaxy.index("    findLeads();") < galaxy.index("graph = ForceGraph3D()")


def test_luminosite_par_vue() -> None:
    """E32 : curseur 50 %–150 %, un par vue ; tout ce qui brille sauf le ciel ; brouillard allégé."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "var BRIGHT_MIN = 0.5, BRIGHT_MAX = 1.5, BRIGHT_DEFAULT = 1;" in galaxy
    assert "return Math.min(BRIGHT_MAX, Math.max(BRIGHT_MIN, number));" in galaxy
    assert 'var brightFlat = clampBright(load("brightFlat", BRIGHT_DEFAULT));' in galaxy
    assert 'var bright3d = clampBright(load("bright3d", BRIGHT_DEFAULT));' in galaxy
    assert "function brightness() { return flat ? brightFlat : bright3d; }" in galaxy
    assert 'if (flat) { brightFlat = level; save("brightFlat", brightFlat); }' in galaxy
    assert 'else { bright3d = level; save("bright3d", bright3d); }' in galaxy
    assert 'document.getElementById("bright").value = String(brightness());' in galaxy  # au changement de vue
    # Opacités réglées à chaque image : multipliées et marquées ; les autres d'après leur valeur de départ.
    assert "material.userData.dynamic = true;\n    material.opacity = Math.min(1, opacity * brightness());" in galaxy
    assert "if (object === sky) return;" in galaxy
    assert "if (!m.transparent || m.userData.dynamic) return;" in galaxy
    assert "if (m.userData.baseOpacity === undefined) m.userData.baseOpacity = m.opacity;" in galaxy
    assert "m.opacity = Math.min(1, m.userData.baseOpacity * brightness());" in galaxy
    assert "object.children.forEach(applyBrightness);" in galaxy
    assert "    applyBrightness(graph.scene());\n  }" in galaxy
    for page in ("index.html", "demo.html"):
        assert '<input id="bright" type="range">' in (WEB / page).read_text(encoding="utf-8")
    assert "brightness" in graph.TEXT_KEYS


def test_aller_a_un_domaine() -> None:
    """E33 : domaines de la légende en boutons ; vol vers le domaine, suivi, second clic = retour."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert 'var button = el("button", "domain");' in galaxy and 'button.type = "button";' in galaxy
    assert 'button.addEventListener("click", function () { focusDomain(d.id); });' in galaxy
    assert "item.appendChild(button);" in galaxy
    assert "var lead = leads[domain];\n    return lead ? targetOf(lead.id, lead.domain) : null;" in galaxy  # sur l'étoile principale
    assert "if (domainFocus && domainFocus.id === id) {\n      unfocus();" in galaxy
    assert "    focused = null;\n    domainFocus = { id: id };" in galaxy
    assert "reach = Math.max(reach, Math.hypot(t.x - p.x, t.y - p.y, t.z - p.z) + starRadius(n));" in galaxy
    assert "var distance = Math.max(FOCUS_DISTANCE, (reach / Math.sin(Math.min(half, halfWide))) * 1.1 + 20);" in galaxy
    assert "if (domainFocus) return domainPlace(domainFocus.id) || { x: 0, y: 0, z: 0 };" in galaxy
    assert "    focused = node;\n    domainFocus = null;" in galaxy  # une étoile remplace le domaine
    assert "    focused = null;\n    domainFocus = null;\n    markLegend();" in galaxy  # retour
    assert ".onBackgroundClick(function () { if (!closeMenu() && (focused || domainFocus)) unfocus(); })" in galaxy
    assert 'b.setAttribute("aria-pressed", String(!!domainFocus && b.__domain === domainFocus.id));' in galaxy
    assert "    legend.hidden = false;\n    markLegend();" in galaxy
    css = (WEB / "style.css").read_text(encoding="utf-8")
    assert '.legend button.domain[aria-pressed="true"]' in css


def test_repere_de_selection() -> None:
    """E34 : anneau autour de l'étoile choisie ou principale ; domaine rappelé dans la légende."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "var SELECT_OPACITY = 0.55, SELECT_SIZE = 7;" in galaxy
    assert "return focused || (domainFocus ? leads[domainFocus.id] : null) || null;" in galaxy
    assert "selectMark.position.set(star.x, star.y, star.z);" in galaxy
    assert "if (!calm) selectMark.material.rotation = now * 0.0003;" in galaxy
    assert "depthWrite: false, depthTest: false," in galaxy and "sprite.raycast = function () {};\n    sprite.visible = false;" in galaxy
    assert "    placeSelectMark(now);\n    placeReadMarks(now);\n    applyBrightness(graph.scene());" in galaxy
    assert "selectMark = buildSelectMark();\n      graph.scene().add(selectMark);" in galaxy
    assert 'if (focused && b.__domain === focused.domain) b.setAttribute("aria-current", "true");' in galaxy
    assert 'else b.removeAttribute("aria-current");' in galaxy
    assert '.legend button.domain[aria-current="true"]' in (WEB / "style.css").read_text(encoding="utf-8")


# --- E35 : place de la fenêtre -----------------------------------------------------------


class FakeScreen:
    def __init__(self, x, y, width, height):
        self.x, self.y, self.width, self.height = x, y, width, height


SCREENS = [FakeScreen(0, 0, 1920, 1080), FakeScreen(1920, 0, 2560, 1440)]


def test_place_de_la_fenetre_lue_avec_prudence(tmp_path: Path) -> None:
    """E35 : fichier absent, abîmé ou farfelu : seules les valeurs valides sont gardées."""
    assert app.load_window_state(None) == {}
    assert app.load_window_state(tmp_path) == {}  # pas encore de fichier
    target = tmp_path / app.WINDOW_FILE
    for broken in ("{", "[1, 2]", "null", '"texte"'):
        target.write_text(broken, encoding="utf-8")
        assert app.load_window_state(tmp_path) == {}, broken
    target.write_text('{"x": 10, "y": 20, "width": 1500, "height": 900, "maximized": true}', encoding="utf-8")
    assert app.load_window_state(tmp_path) == {"x": 10, "y": 20, "width": 1500, "height": 900, "maximized": True}
    target.write_text('{"x": true, "y": 2, "width": 100, "height": 900, "maximized": "oui"}', encoding="utf-8")
    assert app.load_window_state(tmp_path) == {}  # booléen, trop étroit, « oui » : rien
    target.write_text('{"width": 30000, "height": 900, "x": -1500, "y": 40}', encoding="utf-8")
    assert app.load_window_state(tmp_path) == {"x": -1500, "y": 40}  # écran à gauche : x négatif permis
    target.write_text('{"width": 1500, "height": 30000}', encoding="utf-8")
    assert app.load_window_state(tmp_path) == {}  # hauteur démesurée : taille par défaut


def test_place_de_la_fenetre_ecrite_d_un_coup(tmp_path: Path) -> None:
    """E35 : écriture puis relecture ; une erreur d'écriture ne fait jamais échouer la fermeture."""
    state = {"x": 5, "y": 6, "width": 1400, "height": 800, "maximized": False}
    app.save_window_state(tmp_path / "fenetre", state)
    assert app.load_window_state(tmp_path / "fenetre") == {"x": 5, "y": 6, "width": 1400, "height": 800}
    assert not (tmp_path / "fenetre" / (app.WINDOW_FILE + ".tmp")).exists()
    blocked = tmp_path / "fichier"
    blocked.write_text("", encoding="utf-8")
    app.save_window_state(blocked, state)  # « dossier » qui est un fichier : ignoré sans erreur
    app.save_window_state(None, state)


def test_fenetre_rouverte_a_sa_place() -> None:
    """E35 : taille et état agrandi repris ; position seulement si elle tombe sur un écran branché."""
    assert app.window_options({}, SCREENS) == {"width": 1280, "height": 820, "maximized": False}
    kept = {"x": 2000, "y": 100, "width": 1500, "height": 900, "maximized": True}
    assert app.window_options(kept, SCREENS) == kept
    lost = {"x": 5000, "y": 100, "width": 1500, "height": 900}  # écran débranché depuis
    assert app.window_options(lost, SCREENS) == {"width": 1500, "height": 900, "maximized": False}
    assert app.window_options(kept, []) == {"width": 1500, "height": 900, "maximized": True}  # écrans illisibles
    assert app.on_a_screen(-40, 0, SCREENS) is True  # bord gauche un peu hors champ : la barre reste visible
    assert app.on_a_screen(0, 1075, SCREENS) is False  # barre de titre sous l'écran


class FakeNative:
    _scale = 1.5


class FakeWindow:
    def __init__(self, native=None):
        self.native = native
        self.x, self.y, self.width, self.height = 7, 8, 1000, 700


def test_place_lue_a_la_fermeture() -> None:
    """E35 : place donnée par Windows, en pixels logiques ; sinon celle de pywebview."""
    maximized = lambda native: (300, 150, 2400, 1500, True)  # place normale d'une fenêtre agrandie
    assert app.read_window_state(FakeWindow(FakeNative()), maximized) == {
        "x": 200, "y": 100, "width": 1600, "height": 1000, "maximized": True}
    snapped = lambda native: (-10, 0, 1941, 2099, False)  # collée à gauche, bordures invisibles comprises
    assert app.read_window_state(FakeWindow(FakeNative()), snapped) == {
        "x": -6, "y": 0, "width": 1294, "height": 1399, "maximized": False}

    def broken(native):
        raise OSError("GetWindowRect")

    assert app.read_window_state(FakeWindow(FakeNative()), broken) == {
        "x": 7, "y": 8, "width": 1000, "height": 700, "maximized": False}
    assert app.read_window_state(FakeWindow()) == {"x": 7, "y": 8, "width": 1000, "height": 700, "maximized": False}


def test_lecture_windows_sans_winforms() -> None:
    """E35 : la place vient de Windows (collage au bord compris), pas des valeurs de WinForms."""
    source = (Path(app.__file__)).read_text(encoding="utf-8")
    assert "maximized = bool(user32.IsZoomed(hwnd))" in source
    assert "if maximized or user32.IsIconic(hwnd):" in source
    assert "rect = placement.rcNormalPosition" in source
    assert "user32.GetWindowRect(hwnd, ctypes.byref(rect))" in source
    assert "return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top, maximized" in source
    assert "RestoreBounds" not in source and "native.Bounds" not in source
    assert "screens = list(webview.screens)" in source  # proxy : l appeler échoue, la fenêtre se centrait


def test_fenetre_suivie_jusqu_a_la_fermeture(tmp_path: Path, root: Path, monkeypatch) -> None:
    """E35 : la place gardée est donnée à create_window ; la fermeture l'écrit."""
    import webview

    from radastra.config import load_config

    config_path = tmp_path / "config.toml"
    config_path.write_text(f'[vault]\npath = "{root.as_posix()}"\n', encoding="utf-8")
    config = load_config(config_path)
    app.save_window_state(config.ui_storage, {"x": 10, "y": 20, "width": 1500, "height": 900, "maximized": True})

    class Handlers(list):  # comme pywebview : « events.closing += fonction »
        def __iadd__(self, handler):
            self.append(handler)
            return self

    class Events:
        def __init__(self):
            self.closing = Handlers()

    window = FakeWindow(FakeNative())
    window.events = Events()
    calls = {}

    def create(*args, **kwargs):
        calls["window"] = kwargs
        return window

    monkeypatch.setattr(webview, "screens", SCREENS, raising=False)
    monkeypatch.setattr(webview, "create_window", create)
    monkeypatch.setattr(webview, "start", lambda *a, **k: None)
    assert app.run_ui(config) == 0
    options = calls["window"]
    assert (options["x"], options["y"], options["width"], options["height"], options["maximized"]) == (10, 20, 1500, 900, True)
    assert options["min_size"] == app.MIN_SIZE
    assert len(window.events.closing) == 1
    monkeypatch.setattr(app, "win32_rect", lambda native: (300, 150, 2400, 1500, True))
    window.events.closing[0]()  # fermeture
    assert app.load_window_state(config.ui_storage) == {"x": 200, "y": 100, "width": 1600, "height": 1000, "maximized": True}


def test_fenetre_privee_sans_memoire(root: Path, monkeypatch) -> None:
    """E35 : sans dossier de réglages, rien n'est lu ni écrit."""
    import webview

    window = FakeWindow()
    window.events = type("Events", (), {"closing": []})()
    monkeypatch.setattr(webview, "create_window", lambda *a, **k: window)
    monkeypatch.setattr(webview, "start", lambda *a, **k: None)
    assert app.run_ui(config_for(root)) == 0
    assert window.events.closing == []


# --- E36 : écran « À valider » ------------------------------------------------------------


def test_a_valider_lit_la_boite(root: Path) -> None:
    """E36 : propositions déposées par memory_write, les plus récentes d'abord, champs relus."""
    from datetime import datetime

    from radastra.inbox import pending_proposals, write_proposal

    config = config_for(root)
    write_proposal(config, "Ancienne", "Résumé A", "Texte A", "cuisine", ["x"], datetime(2026, 12, 1, 8, 0).astimezone())
    write_proposal(config, "Récente", "Résumé B", "<b>Texte</b> B", "", [], datetime(2026, 12, 4, 9, 30).astimezone())
    data = app.Bridge(config).get_inbox()
    assert data["folder"] == config.inbox_folder and data["unavailable"] is False and data["more"] == 0
    assert [item["title"] for item in data["items"]] == ["Récente", "Ancienne"]
    old = data["items"][1]
    assert old["file"].startswith("2026-12-01 080000 Ancienne") and old["file"].endswith(".md")
    assert (old["domain"], old["summary"], old["tags"], old["too_big"]) == ("cuisine", "Résumé A", ["x"], False)
    assert old["proposed_at"].startswith("2026-12-01T08:00:00")
    assert "Texte A" in old["body"] and "---" not in old["body"]  # le texte, sans l'en-tête
    assert "<b>Texte</b> B" in data["items"][0]["body"]  # renvoyé tel quel : la page le pose en texte


def test_a_valider_ne_cree_rien(root: Path) -> None:
    """E36 : boîte absente : liste vide, et la boîte n'est pas créée (lecture seule)."""
    from radastra.inbox import pending_proposals

    config = config_for(root)
    assert not (root / config.inbox_folder).exists()
    assert pending_proposals(config) == {"folder": config.inbox_folder, "items": [], "unavailable": False, "more": 0}
    assert not (root / config.inbox_folder).exists()


def test_a_valider_fichiers_douteux(root: Path) -> None:
    """E36 : seuls les .md de la boîte ; trop gros sans texte ; en-tête cassé listé par son nom ; plafond 100."""
    from radastra import inbox as inbox_module

    config = config_for(root)
    box = root / config.inbox_folder
    (box / "sous-dossier").mkdir(parents=True)
    (box / "sous-dossier" / "cachée.md").write_text("---\ntitle: non\n---\n", encoding="utf-8")
    (box / "notes.txt").write_text("pas une proposition", encoding="utf-8")
    (box / "dossier.md").mkdir()  # un dossier, même nommé .md, n est pas une proposition
    (box / "d sans titre.md").write_text("juste du texte", encoding="utf-8")
    (box / "a cassé.md").write_text("---\ntitle: [\n---\ntexte", encoding="utf-8")
    (box / "b gros.md").write_text("x" * (inbox_module.MAX_FILE_BYTES + 1), encoding="utf-8")
    (box / "c bizarre.md").write_text("---\ntitle: 42\ntags: pas une liste\nsummary: [1, 2]\n---\nCorps", encoding="utf-8")
    items = {item["file"]: item for item in inbox_module.pending_proposals(config)["items"]}
    assert sorted(items) == ["a cassé.md", "b gros.md", "c bizarre.md", "d sans titre.md"]
    assert items["d sans titre.md"]["title"] == "d sans titre" and items["d sans titre.md"]["body"] == "juste du texte"
    assert items["a cassé.md"]["title"] == "a cassé" and items["a cassé.md"]["body"] == ""
    assert items["b gros.md"]["too_big"] is True and items["b gros.md"]["body"] == ""
    assert (items["c bizarre.md"]["title"], items["c bizarre.md"]["tags"], items["c bizarre.md"]["summary"]) == ("42", [], "[1, 2]")
    for i in range(inbox_module.MAX_SHOWN + 3):
        (box / f"z{i:03d}.md").write_text("---\ntitle: t\n---\n", encoding="utf-8")
    data = inbox_module.pending_proposals(config)
    assert len(data["items"]) == inbox_module.MAX_SHOWN and data["more"] == 7
    assert data["items"][0]["file"] == "z102.md"  # ordre des noms, décroissant


def test_a_valider_boite_detournee(root: Path, tmp_path: Path) -> None:
    """E36 : boîte remplacée par un fichier : « illisible », rien n'est lu."""
    from radastra.inbox import pending_proposals

    config = config_for(root)
    (root / config.inbox_folder).write_text("pas un dossier", encoding="utf-8")
    data = pending_proposals(config)
    assert data["unavailable"] is True and data["items"] == []


def test_a_valider_page() -> None:
    """E36 : bouton, panneau, texte toujours posé en texte ; l'affichage n'écrit rien."""
    inbox_js = (WEB / "inbox.js").read_text(encoding="utf-8")
    assert "if (text !== undefined) node.textContent = text;" in inbox_js
    assert 'el("pre", "body", item.too_big ? texts.inbox_too_big : reveal(item.body))' in inbox_js
    assert 'toggle().textContent = texts.inbox + " (" + count + ")";' in inbox_js
    assert "setCount(data.items.length + (data.more || 0));" in inbox_js
    assert "    if (value) refresh();" in inbox_js  # relu à chaque ouverture
    # Retour sur la fenêtre : seul le compteur est relu, le panneau ne bouge pas
    assert 'window.addEventListener("focus", recount);' in inbox_js
    assert 'document.addEventListener("visibilitychange", recount);' in inbox_js
    recount_body = inbox_js.split("function recount() {")[1].split("\n  }\n")[0]
    assert "setCount(data.items.length + (data.more || 0));" in recount_body
    assert "showList" not in recount_body and "showItem" not in recount_body
    assert "if (document.hidden) return;" in recount_body
    assert ".catch(function () {});" in recount_body
    assert 'if (event.key === "Escape" && !panel().hidden) {' in inbox_js
    assert 'if (!settings.hidden) document.getElementById("settings-toggle").click();' in inbox_js
    assert "if (!panel().hidden) open(false);" in inbox_js
    assert "get_inbox" in (WEB / "bridge.js").read_text(encoding="utf-8")
    assert "if (window.RadastraInbox) window.RadastraInbox.init(texts);" in (WEB / "galaxy.js").read_text(encoding="utf-8")
    for page in ("index.html", "demo.html"):
        html = (WEB / page).read_text(encoding="utf-8")
        assert '<button id="inbox-toggle" type="button" aria-expanded="false" aria-controls="inbox" hidden></button>' in html
        assert '<div id="inbox" class="panel inbox" hidden></div>' in html
    css = (WEB / "style.css").read_text(encoding="utf-8")
    assert ".inbox[hidden], .toolbar button[hidden] { display: none; }" in css
    assert "white-space: pre-wrap;" in css
    # Date et heure au format choisi dans les réglages (E44, E45), comme partout
    assert "window.RadastraDates.formatDateTime(value)" in inbox_js
    assert "inbox_date" not in graph.TEXT_KEYS


# --- E38 : « Ce que Claude a lu » dans la fenêtre ----------------------------------------


def test_lu_par_claude_pont(root: Path) -> None:
    """E38 : get_reads renvoie les lectures récentes ; coupées dans la configuration : enabled faux."""
    from dataclasses import replace as dc_replace
    from datetime import datetime

    from radastra import reads

    config = config_for(root)
    config = dc_replace(config, reads_path=root.parent / "lectures-recentes.json")
    reads.record(config, "jardin/Note.md", "stdio", 12, now=datetime.now().astimezone())
    data = app.Bridge(config).get_reads()
    assert data["enabled"] is True and data["window_minutes"] == 120
    assert [item["path"] for item in data["items"]] == ["jardin/Note.md"]
    off = app.Bridge(dc_replace(config, reads_path=None)).get_reads()
    assert off == {"enabled": False, "items": [], "window_minutes": 120}


def test_lu_par_claude_page() -> None:
    """E38 : bouton et panneau, couronne dorée qui pâlit en 2 heures, relecture sans fenêtre réduite."""
    reads_js = (WEB / "reads.js").read_text(encoding="utf-8")
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    # Panneau : texte toujours posé comme du texte, une ligne par note, total des tokens
    assert "if (text !== undefined) node.textContent = text;" in reads_js
    assert 'button.appendChild(el("span", "title", titles[note.path] || note.path));' in reads_js
    assert 'toggle().textContent = texts.reads + " (" + count + ")";' in reads_js
    assert "setCount(notes.length);" in reads_js
    assert 'texts.reads_total.replace("{tokens}", total)' in reads_js
    assert "if (!last.enabled) {" in reads_js and "texts.reads_off" in reads_js
    assert "window.RadastraGalaxy.focusPath(note.path);" in reads_js
    # Relecture : toutes les 5 s, au retour sur la fenêtre, jamais fenêtre réduite
    assert "var POLL_MS = 5000;" in reads_js and "window.setInterval(refresh, POLL_MS);" in reads_js
    assert 'window.addEventListener("focus", refresh);' in reads_js
    assert "if (document.hidden) return; // fenêtre réduite : rien n'est lu" in reads_js
    assert "window.RadastraBridge.getReads().then(apply).catch(function () {});" in reads_js
    # Un seul panneau à la fois
    assert 'if (!document.getElementById("inbox").hidden) document.getElementById("inbox-toggle").click();' in reads_js
    assert 'document.getElementById("settings-toggle").addEventListener("click", close);' in reads_js
    assert "if (window.RadastraReads) window.RadastraReads.close();" in (WEB / "inbox.js").read_text(encoding="utf-8")
    # Galaxie : couronne dorée, vive puis au quart après 2 heures, puis éteinte
    assert 'var READ_COLOR = "#ffcf7a", READ_OPACITY = 0.55, READ_FLOOR = 0.25, READ_SIZE = 1, READ_PULSE_MS = 120000;' in galaxy
    assert "if (age > readWindowMs) return 0;" in galaxy
    assert "return 1 - (1 - READ_FLOOR) * age / readWindowMs;" in galaxy
    assert "var fresh = moving() && nowMs - readAt[n.id] < READ_PULSE_MS;" in galaxy
    assert "node.__read.visible = false;" in galaxy
    assert "window.RadastraGalaxy = { setReads: setReads, focusPath: focusPath, tour: tour };" in galaxy
    assert "if (window.RadastraReads) window.RadastraReads.init(texts, data.nodes);" in galaxy
    assert "get_reads" in (WEB / "bridge.js").read_text(encoding="utf-8")
    for page in ("index.html", "demo.html"):
        html = (WEB / page).read_text(encoding="utf-8")
        assert '<button id="reads-toggle" type="button" aria-expanded="false" aria-controls="reads" hidden></button>' in html
        assert '<div id="reads" class="panel inbox" hidden></div>' in html
    for key in ("reads", "reads_hint", "reads_empty", "reads_off", "reads_total", "reads_tokens", "reads_desktop", "reads_remote"):
        assert key in graph.TEXT_KEYS, key
        assert t(f"ui.{key}") != f"ui.{key}", key
    assert "{tokens}" in t("ui.reads_total") and "{tokens}" in t("ui.reads_tokens")


# --- E39 : affichage allégé (légende repliable, liens et anneaux cachables) ---------------

def test_affichage_allege() -> None:
    """E39 : légende repliable, liens et anneaux cachables ; les comètes et les lectures restent."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    css = (WEB / "style.css").read_text(encoding="utf-8")
    # Trois choix gardés d'un lancement à l'autre, visibles par défaut
    assert 'var showLinks = load("links", "true") !== "false";' in galaxy
    assert 'var showReads = load("readMarks", "true") !== "false";' in galaxy
    assert 'var legendFolded = load("legendFolded", "false") === "true";' in galaxy
    for key in ("links", "readMarks", "legendFolded"):
        assert f'save("{key}", ' in galaxy, key
    # Légende : la flèche reste visible, avec un nom pour le lecteur d'écran
    assert 'fold.addEventListener("click", function () { setLegendFolded(!legendFolded); });' in galaxy
    assert 'legend.classList.toggle("folded", legendFolded);' in galaxy
    assert "var label = legendFolded ? texts.legend_show : texts.legend_hide;" in galaxy
    assert 'fold.setAttribute("aria-label", label);' in galaxy
    assert 'fold.setAttribute("aria-expanded", String(!legendFolded));' in galaxy
    assert ".legend.folded > :not(.head), .legend.folded h2 { display: none; }" in css
    assert galaxy.index("    markFolded();\n    legend.hidden = false;") > galaxy.index("legend.appendChild(head);")
    # Liens cachés : seule la ligne, pas les comètes (rangées à part par la bibliothèque)
    assert "line.visible = showLinks;" in galaxy
    assert "if (l.__lineObj) l.__lineObj.visible = showLinks;" in galaxy
    assert "photonsObj.visible" not in galaxy
    # Anneaux cachés : la couronne seulement, les lectures restent notées et comptées
    assert "n.__read.visible = showReads && level > 0;" in galaxy
    assert "if (!n.__read.visible) return;" in galaxy
    for page in ("index.html", "demo.html"):
        html = (WEB / page).read_text(encoding="utf-8")
        assert '<input id="links-shown" type="checkbox">' in html
        assert '<input id="read-marks" type="checkbox">' in html
    assert 'document.getElementById("links-shown").checked = showLinks;' in galaxy
    assert 'document.getElementById("read-marks").checked = showReads;' in galaxy
    for key in ("show_links", "read_marks", "legend_hide", "legend_show"):
        assert key in graph.TEXT_KEYS, key
        set_language("en")
        english = t(f"ui.{key}")
        set_language("fr")
        assert english != f"ui.{key}" and t(f"ui.{key}") != f"ui.{key}" and english != t(f"ui.{key}"), key


# --- E40 : vitesse des comètes ------------------------------------------------------------

def test_vitesse_des_cometes() -> None:
    """E40 : un curseur global × 0,25 à × 3, qui multiplie la vitesse de base sans toucher aux écarts."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "var PACE_MIN = 0.25, PACE_MAX = 3, PACE_DEFAULT = 1;" in galaxy
    assert "if (!isFinite(number)) return PACE_DEFAULT;" in galaxy
    assert "return Math.min(PACE_MAX, Math.max(PACE_MIN, number));" in galaxy
    assert 'var cometPace = clampPace(load("cometPace", PACE_DEFAULT));' in galaxy
    assert 'save("cometPace", cometPace);' in galaxy
    # Un seul facteur commun : l'écart propre à chaque lien (0,6 à 1,4) reste
    assert 'return COMET_SPEED * cometPace * cometBrake * (0.6 + 0.8 * phaseOf(a + ">" + b) / (Math.PI * 2));' in galaxy
    assert "graph.linkDirectionalParticleSpeed(function (l) { return cometSpeed(l); });" in galaxy
    assert 'pace.value = String(cometPace);' in galaxy
    for page in ("index.html", "demo.html"):
        assert '<input id="comet-pace" type="range">' in (WEB / page).read_text(encoding="utf-8")
    assert "comet_pace" in graph.TEXT_KEYS
    set_language("en")
    english = t("ui.comet_pace")
    set_language("fr")
    assert english != "ui.comet_pace" and t("ui.comet_pace") not in ("ui.comet_pace", english)


# --- E41 : lire la note dans la fenêtre ---------------------------------------------------

def reader_vault(tmp_path: Path) -> Path:
    vault = tmp_path / "coffre"
    (vault / "cuisine").mkdir(parents=True)
    (vault / "_a_valider").mkdir()
    (vault / "cuisine" / "Pain.md").write_text(
        "---\ntitle: Pain\nsummary: Le pain.\n---\n# Pain\n\nVoir [[Levain]].\n", encoding="utf-8")
    (vault / "cuisine" / "Levain.md").write_text("---\ntitle: Levain\n---\nRafraîchir.\n", encoding="utf-8")
    (vault / "_a_valider" / "Secret.md").write_text("---\ntitle: Secret\n---\nProposition.\n", encoding="utf-8")
    (tmp_path / "dehors.md").write_text("Hors du coffre.\n", encoding="utf-8")
    return vault


def test_lire_une_note_de_la_galaxie(tmp_path: Path) -> None:
    """E41 : le texte sans les propriétés YAML, pour une note de la galaxie."""
    from radastra.ui.reader import note_text

    config = Config(vault_path=reader_vault(tmp_path).resolve())
    result = note_text(config, "cuisine/Pain.md")
    version = result.pop("version")
    assert result == {"found": True, "path": "cuisine/Pain.md", "body": "# Pain\n\nVoir [[Levain]].",
                      "truncated": False, "editable": True}
    assert len(version) == 64  # empreinte du fichier (E43)
    bridge = app.Bridge(config)
    assert bridge.get_note("cuisine/Levain.md")["body"] == "Rafraîchir."
    ids = {node["id"] for node in bridge.get_graph()["nodes"]}
    assert ids == {"cuisine/Pain.md", "cuisine/Levain.md"}  # mêmes notes que la galaxie


@pytest.mark.parametrize("path", [
    "_a_valider/Secret.md",  # boîte : jamais servie
    "../dehors.md", "cuisine/../../dehors.md",  # hors du coffre
    "cuisine/Absente.md", "cuisine", "cuisine/Pain", "",  # inconnue, dossier, sans .md, vide
    "x" * 501,  # trop long : refusé sans rien lire
    None, 3, ["cuisine/Pain.md"], {"path": "cuisine/Pain.md"},  # pas une chaîne
])
def test_lire_autre_chose_refuse(tmp_path: Path, path) -> None:
    """E41 : tout ce qui n'est pas une note de la galaxie donne « introuvable », sans rien lire."""
    from radastra.ui.reader import note_text

    config = Config(vault_path=reader_vault(tmp_path).resolve())
    assert note_text(config, path) == {"found": False}


def test_lire_absolu_refuse(tmp_path: Path) -> None:
    """E41 : un chemin absolu, même vers une vraie note, n'est pas un identifiant d'étoile."""
    from radastra.ui.reader import note_text

    vault = reader_vault(tmp_path)
    config = Config(vault_path=vault.resolve())
    assert note_text(config, str((vault / "cuisine" / "Pain.md").resolve())) == {"found": False}
    assert note_text(config, (vault / "cuisine" / "Pain.md").resolve().as_posix()) == {"found": False}


def test_lire_note_disparue_ou_longue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """E41 : note supprimée depuis l'ouverture : introuvable ; très longue : le début, signalé."""
    from radastra.ui import reader

    vault = reader_vault(tmp_path)
    config = Config(vault_path=vault.resolve())
    monkeypatch.setattr(reader, "MAX_BODY", 10)
    long = reader.note_text(config, "cuisine/Pain.md")
    assert long["truncated"] is True and long["body"] == "# Pain\n\nVo"
    (vault / "cuisine" / "Levain.md").unlink()
    assert reader.note_text(config, "cuisine/Levain.md") == {"found": False}


def test_lire_entete_casse(tmp_path: Path) -> None:
    """E41 : un en-tête YAML cassé n'empêche pas la lecture : la note entière, telle quelle."""
    from radastra.ui.reader import note_text

    vault = reader_vault(tmp_path)
    broken = "---\ntitle: [pas fermé\n---\nTexte.\n"
    (vault / "cuisine" / "Cassée.md").write_text(broken, encoding="utf-8")
    result = note_text(Config(vault_path=vault.resolve()), "cuisine/Cassée.md")
    assert result["found"] is True and result["body"] == broken


def test_lire_la_note_page() -> None:
    """E41 : panneau à droite, texte posé comme du texte, liens vers les étoiles, fermetures."""
    reader_js = (WEB / "reader.js").read_text(encoding="utf-8")
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    # Texte toujours posé comme du texte
    assert "if (text !== undefined) node.textContent = text;" in reader_js
    assert "document.createTextNode(line.slice(last, found.index))" in reader_js
    assert "parent.appendChild(document.createTextNode(found[0]));" in reader_js  # lien inconnu : du texte
    # Liens : seulement vers une étoile, jamais un ![[…]], nom de fichier d'abord puis titre
    assert "if (target && !embedded) {" in reader_js
    assert 'line[found.index - 1] === "!"' in reader_js
    assert 'return byName[name.split("#")[0].split("^")[0].trim().toLowerCase()];' in reader_js
    assert reader_js.index("if (!(stem in byName)) byName[stem] = n.id;") < reader_js.index("if (title && !(title in byName)) byName[title] = n.id;")
    assert "window.RadastraGalaxy.focusPath(event.currentTarget.__target);" in reader_js
    assert "var byName = Object.create(null);" in reader_js  # « __proto__ » reste une simple clé
    # Seule la dernière demande compte ; note absente : message
    assert "if (ticket !== request) return;" in reader_js
    assert "if (!data || !data.found) {" in reader_js and "texts.note_missing" in reader_js
    assert "if (data.truncated) box.appendChild(" in reader_js
    # Un seul panneau à la fois
    assert "if (window.RadastraReads) window.RadastraReads.close();" in reader_js
    assert 'if (!document.getElementById("inbox").hidden) document.getElementById("inbox-toggle").click();' in reader_js
    for name in ("inbox.js", "reads.js"):
        assert "if (window.RadastraReader) window.RadastraReader.close();" in (WEB / name).read_text(encoding="utf-8"), name
    # Galaxie : ouvert au clic, fermé dans le vide ou sur un domaine, rouvert au second clic
    assert "    domainFocus = null;\n    if (window.RadastraReader) window.RadastraReader.open(node);" in galaxy
    assert "if (window.RadastraReader && !window.RadastraReader.isOpen()) window.RadastraReader.open(node);" in galaxy
    assert "  function unfocus() {\n    focused = null;\n    domainFocus = null;\n    markLegend();\n    if (window.RadastraReader) window.RadastraReader.close();" in galaxy
    assert "if (window.RadastraReader) window.RadastraReader.close(); // un domaine n'est pas une note" in galaxy
    assert 'if (event.key !== "Escape" || current === null) return;' in reader_js
    assert "else close();" in reader_js
    assert "get_note" in (WEB / "bridge.js").read_text(encoding="utf-8")
    for page in ("index.html", "demo.html"):
        assert '<div id="note" class="panel inbox reader" hidden></div>' in (WEB / page).read_text(encoding="utf-8")
    for key in ("note_close", "note_missing", "note_truncated"):
        assert key in graph.TEXT_KEYS, key
        set_language("en")
        english = t(f"ui.{key}")
        set_language("fr")
        assert english != f"ui.{key}" and t(f"ui.{key}") not in (f"ui.{key}", english), key


def test_lire_ne_compte_pas_comme_claude() -> None:
    """E41 : la fenêtre ne note aucune lecture (E38 ne compte que les lectures de Claude)."""
    source = (Path(app.__file__).parent / "reader.py").read_text(encoding="utf-8")
    assert "reads" not in source.replace("reader", "")


def test_lire_trop_long_sans_rien_lire(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """E41 : identifiant trop long ou pas une chaîne : refusé avant même de construire l'index."""
    from radastra.ui import reader

    def forbidden(config):
        raise AssertionError("index construit")

    monkeypatch.setattr(reader, "get_index", forbidden)
    config = Config(vault_path=reader_vault(tmp_path).resolve())
    for path in ("x" * 501, "", None, 7):
        assert reader.note_text(config, path) == {"found": False}


def test_lire_tous_les_domaines_en_local(tmp_path: Path) -> None:
    """E41, E1 : comme la galaxie, la lecture ignore le filtre des domaines visibles à distance."""
    from radastra.ui.reader import note_text

    vault = reader_vault(tmp_path)
    (vault / "musique").mkdir()
    (vault / "musique" / "Guitare.md").write_text("---\ntitle: Guitare\n---\nAccords.\n", encoding="utf-8")
    config = Config(vault_path=vault.resolve(), visible_domains=frozenset({"cuisine"}))
    assert "musique/Guitare.md" in {n["id"] for n in app.Bridge(config).get_graph()["nodes"]}
    assert note_text(config, "musique/Guitare.md")["body"] == "Accords."


def test_lire_titre_pas_en_double() -> None:
    """E41 : le titre est en haut du panneau ; un premier « # <titre> » identique n'est pas répété."""
    reader_js = (WEB / "reader.js").read_text(encoding="utf-8")
    assert "if (first && first[1].toLowerCase() === String(title || \"\").replace(/\u2019/g, \"'\").toLowerCase()) {" in reader_js
    assert "while (lines.length && !lines[0].trim()) lines.shift();" in reader_js
    assert "showBody(box, data.body, node.title);" in reader_js


# --- E42 : forme selon le type ------------------------------------------------------------

def test_formes_selon_le_type() -> None:
    """E42 : le cœur prend la forme du type ; légende et fiche le disent ; case pour tout remettre en rond."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert 'decision: "diamond", preference: "diamond",' in galaxy
    assert 'person: "square", client: "square",' in galaxy
    assert 'idea: "triangle",' in galaxy and 'equipment: "hexagon",' in galaxy
    # Type inconnu, absent ou piégé (« __proto__ », « constructor ») : le rond
    assert "if (!shapes) return \"round\";" in galaxy
    assert 'return Object.prototype.hasOwnProperty.call(SHAPE_OF, node.type) ? SHAPE_OF[node.type] : "round";' in galaxy
    assert 'if (shape === "round") return coreGlow();' in galaxy
    # Le matériau dépend de la forme : deux formes ne partagent jamais un matériau
    assert 'var key = hex + (node.stale ? ":pale" : "") + ":" + shape;' in galaxy
    assert "map: coreShape(shape)," in galaxy
    # Jamais la forme seule : type écrit dans la fiche, formes nommées dans la légende
    assert 'if (node.type) meta.push(texts.type + " : " + typeLabel(node.type));' in galaxy
    assert "return Object.prototype.hasOwnProperty.call(texts, key) && texts[key] ? texts[key] : String(type);" in galaxy
    assert "if (shapes) showShapes(legend);" in galaxy
    assert 'box.appendChild(el("div", "shape", SHAPE_SIGN[s] + " " + types[s].map(typeLabel).join(", ")));' in galaxy
    assert 'box.appendChild(el("div", "shape", SHAPE_SIGN.round + " " + texts.shapes_other));' in galaxy
    # Case : gardée, et tout est redessiné
    assert 'var shapes = load("shapes", "false") === "true";' in galaxy  # décochée par défaut
    assert 'save("shapes", shapes);' in galaxy
    assert "data.nodes.forEach(function (n) { if (n.__core) n.__core.material = coreMaterial(n); });" in galaxy
    assert 'document.getElementById("shapes").checked = shapes;' in galaxy
    for page in ("index.html", "demo.html"):
        assert '<input id="shapes" type="checkbox">' in (WEB / page).read_text(encoding="utf-8")
    types = ["project", "client", "equipment", "idea", "decision", "person", "preference", "hub", "reference"]
    for key in ["type", "shapes", "shapes_legend", "shapes_other"] + [f"type_{t}" for t in types]:
        assert key in graph.TEXT_KEYS, key
        set_language("en")
        english = t(f"ui.{key}")
        set_language("fr")
        assert english != f"ui.{key}" and t(f"ui.{key}") != f"ui.{key}", key


def test_formes_coherentes() -> None:
    """E42 : les types qui ne vieillissent jamais (H7) sont en losange ; chaque type à forme a un nom."""
    from radastra.lint import NEVER_STALE

    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    block = galaxy[galaxy.index("var SHAPE_OF = {"):galaxy.index("var SHAPE_ORDER")]
    shaped = dict(re.findall(r'(\w+): "(\w+)"', block))
    assert shaped and all(shaped[kind] == "diamond" for kind in NEVER_STALE)
    for kind in shaped:
        assert f"type_{kind}" in graph.TEXT_KEYS, kind


# --- E43 : modifier une note ---------------------------------------------------------------


def opened(config: Config, path: str) -> dict:
    """La note telle que la fenêtre l'ouvre (E41), avec son empreinte."""
    from radastra.ui.reader import note_text

    return note_text(config, path)


def test_modifier_garde_l_entete(tmp_path: Path) -> None:
    """E43 : le texte change, l'en-tête est recopié tel quel, sauf la date `updated`."""
    from radastra.ui.reader import save_note

    vault = reader_vault(tmp_path)
    note = vault / "cuisine" / "Pain.md"
    note.write_text("---\ntitle: Pain\nsummary: 'Le pain : simple'\nupdated: 2026-01-02\ntags: [a, b]\n---\n"
                    "# Pain\n\nAncien.\n", encoding="utf-8")
    config = Config(vault_path=vault.resolve())
    result = save_note(config, "cuisine/Pain.md", "# Pain\r\n\r\nNouveau.\n\n\n", opened(config, "cuisine/Pain.md")["version"],
                       today=date(2026, 12, 12))
    assert result["saved"] is True and result["updated"] == "2026-12-12"
    assert note.read_bytes() == ("---\ntitle: Pain\nsummary: 'Le pain : simple'\nupdated: 2026-12-12\ntags: [a, b]\n---\n"
                                 "# Pain\n\nNouveau.\n").encode("utf-8")
    assert result["version"] == opened(config, "cuisine/Pain.md")["version"]  # on peut réenregistrer aussitôt
    assert not list(note.parent.glob(".*radastra-tmp"))  # aucun fichier temporaire laissé


def test_modifier_sans_date_ni_entete(tmp_path: Path) -> None:
    """E43 : pas de ligne `updated` : rien n'est ajouté ; note sans en-tête : le texte seul."""
    from radastra.ui.reader import save_note

    vault = reader_vault(tmp_path)
    config = Config(vault_path=vault.resolve())
    levain = vault / "cuisine" / "Levain.md"
    result = save_note(config, "cuisine/Levain.md", "Nourrir.", opened(config, "cuisine/Levain.md")["version"])
    assert result == {"saved": True, "version": result["version"], "updated": None}
    assert levain.read_text(encoding="utf-8") == "---\ntitle: Levain\n---\nNourrir.\n"
    nue = vault / "cuisine" / "Nue.md"
    nue.write_text("Sans en-tête.\n", encoding="utf-8")
    assert save_note(config, "cuisine/Nue.md", "Changé.", opened(config, "cuisine/Nue.md")["version"])["saved"]
    assert nue.read_text(encoding="utf-8") == "Changé.\n"


def test_modifier_refuse_si_le_fichier_a_change(tmp_path: Path) -> None:
    """E43 : modifiée ailleurs depuis l'ouverture (par Claude Code…) : rien n'est écrit."""
    from radastra.ui.reader import save_note

    vault = reader_vault(tmp_path)
    config = Config(vault_path=vault.resolve())
    version = opened(config, "cuisine/Pain.md")["version"]
    note = vault / "cuisine" / "Pain.md"
    other = note.read_text(encoding="utf-8") + "Ajout de Claude.\n"
    note.write_text(other, encoding="utf-8")
    assert save_note(config, "cuisine/Pain.md", "Écrasé ?", version) == {"saved": False, "reason": "changed"}
    assert note.read_text(encoding="utf-8") == other


@pytest.mark.parametrize("path", [
    "_a_valider/Secret.md", "../dehors.md", "cuisine/Absente.md", "cuisine", "", "x" * 501, None, 3,
])
def test_modifier_autre_chose_refuse(tmp_path: Path, path) -> None:
    """E43 : seulement une note de la galaxie ; jamais la boîte, jamais hors du coffre, jamais une création."""
    from radastra.ui.reader import save_note

    vault = reader_vault(tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    result = save_note(Config(vault_path=vault.resolve()), path, "Texte.", "0" * 64)
    assert result == {"saved": False, "reason": "missing"}
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("body, version", [(None, "v"), (3, "v"), ("x" * 200_001, "v"), ("Texte.", None)])
def test_modifier_texte_invalide(tmp_path: Path, body, version) -> None:
    """E43 : texte qui n'est pas une chaîne, trop long, ou sans empreinte : refusé sans rien lire."""
    from radastra.ui import reader

    config = Config(vault_path=reader_vault(tmp_path).resolve())
    assert reader.save_note(config, "cuisine/Pain.md", body, version) == {"saved": False, "reason": "refused"}


def test_modifier_entete_casse_ou_trop_longue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """E43 : en-tête illisible ou note tronquée à l'affichage : pas modifiable ici."""
    from radastra.ui import reader

    vault = reader_vault(tmp_path)
    config = Config(vault_path=vault.resolve())
    broken = "---\ntitle: [pas fermé\n---\nTexte.\n"
    (vault / "cuisine" / "Cassée.md").write_text(broken, encoding="utf-8")
    data = reader.note_text(config, "cuisine/Cassée.md")
    assert data["editable"] is False
    assert reader.save_note(config, "cuisine/Cassée.md", "X", data["version"]) == {"saved": False, "reason": "refused"}
    assert (vault / "cuisine" / "Cassée.md").read_text(encoding="utf-8") == broken
    monkeypatch.setattr(reader, "MAX_BODY", 10)
    assert reader.note_text(config, "cuisine/Pain.md")["editable"] is False


def test_modifier_disque_refuse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """E43 : le disque refuse l'écriture : la note reste intacte, aucun fichier temporaire."""
    from radastra.ui import reader

    vault = reader_vault(tmp_path)
    config = Config(vault_path=vault.resolve())
    note = vault / "cuisine" / "Pain.md"
    before = note.read_bytes()

    def broken(source, target):
        raise OSError("disque plein")

    monkeypatch.setattr(reader.os, "replace", broken)
    result = reader.save_note(config, "cuisine/Pain.md", "Neuf.", opened(config, "cuisine/Pain.md")["version"])
    assert result == {"saved": False, "reason": "failed"}
    assert note.read_bytes() == before and not list(note.parent.glob(".*radastra-tmp"))


def test_modifier_la_note_page() -> None:
    """E43 : bouton seulement si modifiable, texte en propriété, empreinte renvoyée, rien perdu sans confirmation."""
    reader_js = (WEB / "reader.js").read_text(encoding="utf-8")
    bridge_js = (WEB / "bridge.js").read_text(encoding="utf-8")
    assert "if (data && data.found && data.editable) {" in reader_js
    assert "area.value = data.body;" in reader_js and "innerHTML" not in reader_js
    assert "window.RadastraBridge.saveNote(data.path, body, data.version)" in reader_js
    assert "window.pywebview.api.save_note(path, body, version)" in bridge_js
    # Modifications non enregistrées : confirmation avant de fermer, changer d'étoile ou annuler
    assert "window.confirm" not in reader_js  # une boîte système figerait toute la galaxie
    assert "if (!dirty()) { then(); return; }" in reader_js
    assert 'yes.addEventListener("click", function () { editor = null; then(); });' in reader_js
    assert "if (dirty()) { leave(function () { open(node); }); return; }" in reader_js
    assert "if (dirty()) { leave(close); return; }" in reader_js
    assert "leave(function () { show(shown.node, shown.data); });" in reader_js
    assert "if (editor !== null) cancelEditing();" in reader_js
    # Ctrl+S enregistre ; un seul enregistrement à la fois ; échec : on reste dans l'éditeur
    assert '(event.key === "s" || event.key === "S")' in reader_js and "event.preventDefault();" in reader_js
    assert "if (button.disabled) return;" in reader_js
    assert 'reason === "changed" ? texts.note_changed' in reader_js
    for key in ("note_edit", "note_save", "note_cancel", "note_saving", "note_saved", "note_changed",
                "note_refused", "note_failed", "note_discard", "note_shortcut", "note_discard_yes", "note_discard_no"):
        assert key in graph.TEXT_KEYS, key
        set_language("en")
        english = t(f"ui.{key}")
        set_language("fr")
        assert english != f"ui.{key}" and t(f"ui.{key}") not in (f"ui.{key}", english), key


def test_date_lisible() -> None:
    """E7, E41, E44 : la date de mise à jour passe par dates.js ; sans format régional, celui de la langue."""
    reader_js = (WEB / "reader.js").read_text(encoding="utf-8")
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "formatDate(node.updated)" in reader_js and "window.RadastraDates.formatDate(node.updated)" in galaxy
    assert "window.RadastraDates.formatDate(value)" in reader_js
    assert {"date", "time"} <= set(graph.TEXT_KEYS)
    assert (t("ui.date"), t("ui.time")) == ("{dd}.{MM}.{yyyy}", "{HH}:{mm}")
    set_language("en")
    assert t("ui.date") == "{yyyy}-{MM}-{dd}"
    set_language("fr")


def test_ouvrir_un_panneau_reglages_ouverts() -> None:
    """E47 : les autres panneaux sont fermés AVANT d'ouvrir le nouveau.

    Fermer les Réglages ferme aussi les panneaux ouverts : dans l'ordre inverse,
    le panneau demandé se refermait aussitôt et l'écran restait vide.
    """
    for name in ("inbox.js", "reads.js"):
        js = (WEB / name).read_text(encoding="utf-8")
        body = js[js.index("function open(value) {") :]
        closing = body.index('document.getElementById("settings-toggle").click();')
        assert closing < body.index("panel().hidden = !value;"), name
    reader_js = (WEB / "reader.js").read_text(encoding="utf-8")
    body = reader_js[reader_js.index("function open(node) {") :]
    assert body.index("closeOthers();") < body.index("var ticket = ++request;") < body.index("current = node.id;")


def test_clic_sur_une_etoile_sans_evenement_comme_duree() -> None:
    """E12 : la bibliothèque appelle le clic avec (étoile, événement) ; focusOn ne reçoit que
    l'étoile. Sinon l'événement devient la durée du vol et la caméra finit à NaN (écran noir)."""
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "function focusOn(node, duration) {" in galaxy
    assert ".onNodeClick(focusOn)" not in galaxy
    assert ".onNodeClick(function (node) { focusOn(nearestStar(node)); })" in galaxy  # E59 : l'étoile visée, jamais l'événement


def test_version_dans_les_donnees(root: Path) -> None:
    """E57 : la page reçoit la version, affichée en bas des Réglages ; jamais dans la démo."""
    from radastra import version
    from radastra.ui.demo import demo_script

    write(root, "cuisine/Pain.md")
    assert graph.graph_data(config_for(root), TODAY)["version"] == version()
    assert f'"version": "{version()}"' not in demo_script("fr")
    web = Path(graph.__file__).parent / "web"
    assert '<p id="app-version" class="app-version" hidden></p>' in (web / "index.html").read_text(encoding="utf-8")
    assert '      appVersion.textContent = data && data.version ? "Radastra " + data.version : "";' in (
        web / "galaxy.js"
    ).read_text(encoding="utf-8")


def test_voir_les_nouveautes(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """E61 : le bouton ouvre la page des versions dans le navigateur, à une adresse fixée par Python."""
    import webbrowser

    asked: list[str] = []
    monkeypatch.setattr(webbrowser, "open", lambda url: asked.append(url) or True)
    bridge = app.Bridge(config_for(root))
    assert asked == []  # rien ne s'ouvre sans clic
    assert bridge.open_releases() == {"ok": True}
    assert asked == ["https://github.com/Stealtharrow90/radastra/releases"]

    def broken(url: str) -> bool:
        raise webbrowser.Error("aucun navigateur")

    monkeypatch.setattr(webbrowser, "open", broken)
    assert bridge.open_releases() == {"ok": False}
    web = Path(graph.__file__).parent / "web"
    assert '<button id="whats-new" type="button" hidden></button>' in (web / "index.html").read_text(encoding="utf-8")
    assert "window.RadastraBridge.openReleases()" in (web / "galaxy.js").read_text(encoding="utf-8")
