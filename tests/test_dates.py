"""Formats de date et d'heure de la fenêtre (section 22, E44 à E46)."""

import json
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from radastra.config import Config
from radastra.i18n import set_language, t
from radastra.ui import app, graph, region

WEB = app.WEB_DIR


@pytest.fixture(autouse=True)
def french():
    set_language("fr")


# --- E44, E45 : format régional lu dans Windows ---------------------------------------------


@pytest.mark.parametrize(
    ("pattern", "model"),
    [
        ("dd.MM.yyyy", "{dd}.{MM}.{yyyy}"),
        ("M/d/yyyy", "{M}/{d}/{yyyy}"),
        ("yyyy-MM-dd", "{yyyy}-{MM}-{dd}"),
        ("dd/MM/yy", "{dd}/{MM}/{yy}"),
        ("HH:mm", "{HH}:{mm}"),
        ("h:mm tt", "{h}:{mm} {tt}"),
        ("H' h 'mm", "{H} h {mm}"),  # texte entre apostrophes gardé
        ("yyyy'年'M'月'd'日'", "{yyyy}年{M}月{d}日"),
    ],
)
def test_format_windows_en_modele(pattern: str, model: str) -> None:
    """E44, E45 : chaque morceau numérique de Windows devient un morceau de la page."""
    assert region.to_template(pattern) == model


@pytest.mark.parametrize("pattern", ["", "dd-MMM-yy", "dddd d MMMM yyyy", "gg yyyy", "d.M.yyyy f"])
def test_format_windows_non_numerique(pattern: str) -> None:
    """E44 : nom du mois ou du jour, ère, lettre inconnue : on ne devine pas, la page prend la langue."""
    assert region.to_template(pattern) is None


def test_accolades_retirees() -> None:
    """E44 : une accolade dans le format Windows ne peut pas fabriquer un faux morceau."""
    assert region.to_template("'{x}'dd") == "x{dd}"


def test_hors_windows_rien(monkeypatch: pytest.MonkeyPatch) -> None:
    """E44 : ailleurs que sous Windows, aucun format régional (la page suit la langue)."""
    monkeypatch.setattr(sys, "platform", "linux")
    assert region.regional_formats() == {"date": None, "time": None, "am": None, "pm": None}


@pytest.mark.skipif(sys.platform != "win32", reason="Windows seulement")
def test_windows_repond() -> None:
    """E44 : sous Windows, la date courte et l'heure courte arrivent en modèles."""
    formats = region.regional_formats()
    assert set(formats) == {"date", "time", "am", "pm"}
    for key in ("date", "time"):
        assert formats[key] is None or "{" in formats[key]


def test_formats_envoyes_a_la_page(tmp_path: Path) -> None:
    """E44 : get_graph() envoie les formats régionaux avec les textes."""
    (tmp_path / "cuisine").mkdir()
    (tmp_path / "cuisine" / "Pain.md").write_text("---\ntitle: Pain\n---\n", encoding="utf-8")
    data = graph.graph_data(Config(vault_path=tmp_path.resolve()), date(2026, 12, 13))
    assert data["formats"] == region.regional_formats()


# --- E44, E45 : mise en forme dans la page (dates.js, exécuté par Node) ------------------------


def run_dates(expression: str, formats: dict | None = None, stored: dict | None = None):
    """Exécute dates.js avec Node et renvoie la valeur de l'expression (JSON)."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node absent : dates.js n'est vérifié que par lecture")
    texts = {key: t(f"ui.{key}") for key in graph.TEXT_KEYS}
    script = (
        "const store = " + json.dumps(stored or {}) + ";\n"
        "global.window = { localStorage: { getItem: k => (k in store ? store[k] : null),"
        " setItem: (k, v) => { store[k] = String(v); } } };\n"
        + (WEB / "dates.js").read_text(encoding="utf-8")
        + "\nconst D = window.RadastraDates;\n"
        + "D.init(" + json.dumps(formats) + ", " + json.dumps(texts) + ");\n"
        + "process.stdout.write(JSON.stringify(" + expression + "));\n"
    )
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True, encoding="utf-8")
    return json.loads(result.stdout)


STAMP = "2026-12-13T17:05:09+01:00"


def test_automatique_suit_windows() -> None:
    """E44, E45 : « Automatique » prend le format régional reçu de Python."""
    formats = {"date": "{M}/{d}/{yyyy}", "time": "{h}:{mm} {tt}", "am": "AM", "pm": "PM"}
    assert run_dates(f"[D.formatDate('{STAMP}'), D.formatTime('{STAMP}')]", formats) == ["12/13/2026", "5:05 PM"]


def test_automatique_sans_windows_suit_la_langue() -> None:
    """E44, E45 : sans format régional, celui de la langue (13.12.2026, 17:05 en français)."""
    nothing = {"date": None, "time": None, "am": None, "pm": None}
    assert run_dates(f"D.formatDateTime('{STAMP}')", nothing) == "13.12.2026 17:05"
    assert run_dates("D.formatDate('2026-12-13')") == "13.12.2026"


def test_formats_fixes() -> None:
    """E44 : les quatre formats fixes, quel que soit le format régional."""
    formats = {"date": "{yyyy}/{MM}/{dd}", "time": None, "am": None, "pm": None}
    shown = run_dates("['dmy-dot', 'dmy-slash', 'mdy-slash', 'iso'].map(c => D.formatDate('2026-03-07', c))", formats)
    assert shown == ["07.03.2026", "07/03/2026", "03/07/2026", "2026-03-07"]


def test_heure_12_et_24() -> None:
    """E45 : 24 h toujours sur deux chiffres ; 12 h avec minuit = 12 AM et midi = 12 PM."""
    hours = ["2026-12-13T00:05", "2026-12-13T09:30", "2026-12-13T12:00", "2026-12-13T23:59"]
    assert run_dates(f"{json.dumps(hours)}.map(v => D.formatTime(v, '24'))") == ["00:05", "09:30", "12:00", "23:59"]
    assert run_dates(f"{json.dumps(hours)}.map(v => D.formatTime(v, '12'))") == [
        "12:05 AM", "9:30 AM", "12:00 PM", "11:59 PM",
    ]


def test_mots_am_pm_de_windows() -> None:
    """E45 : en 12 h, les mots AM et PM viennent de Windows quand il en donne."""
    formats = {"date": None, "time": None, "am": "vorm.", "pm": "nachm."}
    assert run_dates("D.formatTime('2026-12-13T08:15', '12')", formats) == "8:15 vorm."


def test_valeur_illisible() -> None:
    """E44 : une date illisible est rendue telle quelle ; sans heure, pas d'heure inventée."""
    assert run_dates("[D.formatDate('bientôt'), D.formatTime('2026-12-13'), D.formatDateTime('')]") == [
        "bientôt", "", "",
    ]


def test_choix_garde_dans_la_fenetre() -> None:
    """E44, E45 : le choix est lu et écrit dans le stockage de la fenêtre ; une valeur inconnue = Automatique."""
    stored = {"radastra.dateFormat": "iso", "radastra.timeFormat": "n'importe quoi"}
    assert run_dates("[D.choice('date'), D.choice('time')]", stored=stored) == ["iso", "auto"]
    assert run_dates("(D.setChoice('time', '12'), [D.choice('time'), store['radastra.timeFormat']])") == ["12", "12"]


# --- E44, E45 : les réglages et les quatre endroits ---------------------------------------------


def test_listes_dans_les_reglages() -> None:
    """E44, E45 : deux listes dans les Réglages des deux pages, remplies par galaxy.js."""
    for page in ("index.html", "demo.html"):
        html = (WEB / page).read_text(encoding="utf-8")
        assert '<select id="date-format"></select>' in html and '<select id="time-format"></select>' in html
        assert html.index('src="dates.js"') < html.index('src="inbox.js"')
    galaxy = (WEB / "galaxy.js").read_text(encoding="utf-8")
    assert "window.RadastraDates.init(data.formats, texts)" in galaxy
    assert "window.RadastraDates.setChoice(kind, event.target.value)" in galaxy
    for key in ("date_format", "time_format", "format_auto", "time_24", "time_12"):
        assert key in graph.TEXT_KEYS and t(f"ui.{key}") != f"ui.{key}"


def test_quatre_endroits_meme_format() -> None:
    """E44, E45 : fiche, lecture, « À valider » et « Lu par Claude » passent tous par dates.js."""
    uses = {
        "galaxy.js": "RadastraDates.formatDate(node.updated)",
        "reader.js": "RadastraDates.formatDate(value)",
        "inbox.js": "RadastraDates.formatDateTime(value)",
        "reads.js": "RadastraDates.formatTime(value)",
    }
    for name, call in uses.items():
        assert call in (WEB / name).read_text(encoding="utf-8"), name


def test_commandes_restent_en_iso() -> None:
    """E46 : les commandes texte gardent la date ISO, quel que soit le réglage de la fenêtre."""
    usage = (Path(app.__file__).parents[1] / "usage.py").read_text(encoding="utf-8")
    assert "day=day.isoformat()" in usage
