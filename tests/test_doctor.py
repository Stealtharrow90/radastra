"""Diagnostic de l'installation (section 20, I1 à I10)."""

import os
import socket
import stat
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from radastra import doctor
from radastra.i18n import set_language

AUDIENCE = "aud-secret-0123456789"


@pytest.fixture(autouse=True)
def french():
    set_language("fr")


class FakeNetwork:
    """Remplace le réseau : code renvoyé selon https ou non, et appels notés."""

    def __init__(self, local: int | None = 403, online: int | None = 401):
        self.local, self.online, self.calls = local, online, []

    def __call__(self, host: str, port: int, https: bool, timeout: float) -> int | None:
        self.calls.append((host, port, https))
        return self.online if https else self.local


def setup(tmp_path: Path, monkeypatch, remote: str = "", vault_extra: str = "", git: bool = True) -> Path:
    vault_dir = tmp_path / "coffre"
    (vault_dir / "jardin").mkdir(parents=True)
    (vault_dir / "jardin" / "Note.md").write_text("---\ntitle: Note\n---\n", encoding="utf-8")
    if git:
        (vault_dir / ".git").mkdir()
        (vault_dir / ".gitattributes").write_text("* text=auto eol=lf\n", encoding="utf-8")
    if remote == "":
        remote = (
            '[remote]\ndomains = ["Jardin"]\nteam_domain = "equipe.cloudflareaccess.com"\n'
            f'audience = "{AUDIENCE}"\npublic_host = "memoire.example.com"\n'
        )
    config_file = tmp_path / "Radastra" / "config.toml"
    config_file.parent.mkdir()
    config_file.write_text(f'[vault]\npath = "{vault_dir.as_posix()}"\n{vault_extra}{remote}', encoding="utf-8")
    monkeypatch.setenv("RADASTRA_CONFIG", str(config_file))
    return config_file


def statuses(checks) -> list[str]:
    return [check.status for check in checks]


def text_of(checks) -> str:
    return doctor.report(checks)[0]


def test_tout_en_ordre(tmp_path: Path, monkeypatch) -> None:
    """I1, I3, I4 : tout OK, code 0 ; I8 : journal absent, pas créé ; I10 : pas d'audience."""
    config_file = setup(tmp_path, monkeypatch)
    network = FakeNetwork()
    checks = doctor.diagnose(probe=network)
    text, code = doctor.report(checks)
    assert set(statuses(checks)) == {"ok"} and code == 0
    assert "Tout est en ordre" in text
    assert "RADASTRA_CONFIG" in text and "1 notes servies" in text
    assert AUDIENCE not in text
    assert not (config_file.parent / "usage.jsonl").exists()
    assert network.calls == [("127.0.0.1", 8765, False)]  # I9 : rien en ligne sans --online


def test_configuration_absente(tmp_path: Path, monkeypatch) -> None:
    """I2 : erreur avec le message, rien d'autre, code 1."""
    monkeypatch.setenv("RADASTRA_CONFIG", str(tmp_path / "absente.toml"))
    network = FakeNetwork()
    checks = doctor.diagnose(probe=network)
    text, code = doctor.report(checks)
    assert statuses(checks) == ["error"] and code == 1
    assert "absente.toml" in text
    assert network.calls == []


def test_configuration_invalide(tmp_path: Path, monkeypatch) -> None:
    config_file = setup(tmp_path, monkeypatch, vault_extra="[server]\nport = 80\n")
    assert config_file.exists()
    checks = doctor.diagnose(probe=FakeNetwork())
    assert statuses(checks) == ["error"]


def test_coffre_sans_git(tmp_path: Path, monkeypatch) -> None:
    """I4 : ni .git ni .gitattributes → deux points d'attention, pas d'erreur."""
    setup(tmp_path, monkeypatch, git=False)
    checks = doctor.diagnose(probe=FakeNetwork())
    text, code = doctor.report(checks)
    assert statuses(checks).count("warn") == 2 and code == 0
    assert "dépôt Git" in text and "* text=auto eol=lf" in text


def test_gitattributes_sans_la_ligne(tmp_path: Path, monkeypatch) -> None:
    setup(tmp_path, monkeypatch)
    (tmp_path / "coffre" / ".gitattributes").write_text("*.png binary\n", encoding="utf-8")
    assert "warn" in statuses(doctor.diagnose(probe=FakeNetwork()))


def test_domaine_distant_sans_dossier(tmp_path: Path, monkeypatch) -> None:
    """I5 : faute de frappe → erreur qui la nomme ; casse ignorée pour les autres."""
    remote = '[remote]\ndomains = ["Jardin", "aquariophile"]\nteam_domain = "e.cloudflareaccess.com"\naudience = "a"\n'
    setup(tmp_path, monkeypatch, remote=remote)
    checks = doctor.diagnose(probe=FakeNetwork())
    text, code = doctor.report(checks)
    assert code == 1
    assert "sans dossier dans le coffre : aquariophile." in text


def test_rien_a_distance(tmp_path: Path, monkeypatch) -> None:
    """I5, I6 : aucun domaine, Access non réglé → attention, pas erreur."""
    setup(tmp_path, monkeypatch, remote="[remote]\ndomains = []\n")
    checks = doctor.diagnose(probe=FakeNetwork(local=None))
    text, code = doctor.report(checks)
    assert code == 0
    assert "claude.ai ne verra aucune note" in text
    assert "refusera de démarrer" in text
    assert "Aucun serveur HTTP" in text


@pytest.mark.parametrize(
    ("local", "status", "words"),
    [
        (403, "ok", "refuse les requêtes sans jeton"),
        (None, "warn", "Aucun serveur HTTP"),
        (200, "error", "la protection ne fonctionne pas"),
        (204, "error", "la protection ne fonctionne pas"),
        (404, "warn", "répond 404 au lieu de 403"),
    ],
)
def test_serveur_local(tmp_path: Path, monkeypatch, local, status, words) -> None:
    """I7."""
    setup(tmp_path, monkeypatch)
    checks = doctor.diagnose(probe=FakeNetwork(local=local))
    server = next(c for c in checks if "127.0.0.1:8765" in c.text)
    assert server.status == status and words in server.text


@pytest.mark.parametrize(
    ("online", "status", "words"),
    [
        (401, "ok", "protégée par Cloudflare Access (401)"),
        (403, "ok", "protégée par Cloudflare Access (403)"),
        (200, "error", "n'est pas protégée"),
        (302, "warn", "répond 302"),
        (None, "warn", "ne répond pas"),
    ],
)
def test_adresse_publique(tmp_path: Path, monkeypatch, online, status, words) -> None:
    """I9 : seulement avec --online, en HTTPS sur le port 443."""
    setup(tmp_path, monkeypatch)
    network = FakeNetwork(online=online)
    checks = doctor.diagnose(online=True, probe=network)
    assert ("memoire.example.com", 443, True) in network.calls
    assert checks[-1].status == status and words in checks[-1].text


def test_adresse_publique_absente(tmp_path: Path, monkeypatch) -> None:
    setup(tmp_path, monkeypatch, remote='[remote]\ndomains = ["jardin"]\n')
    network = FakeNetwork()
    checks = doctor.diagnose(online=True, probe=network)
    assert checks[-1].status == "warn" and "public_host" in checks[-1].text
    assert not any(https for _, _, https in network.calls)


def test_journal_de_mesure(tmp_path: Path, monkeypatch) -> None:
    """I8 : présent → taille ; lecture seule → attention ; mesure coupée → OK."""
    config_file = setup(tmp_path, monkeypatch)
    usage = config_file.parent / "usage.jsonl"
    usage.write_text("x" * 10, encoding="utf-8")
    assert "(10 octets)" in text_of(doctor.diagnose(probe=FakeNetwork()))
    os.chmod(usage, stat.S_IREAD)
    try:
        assert "lecture seule" in text_of(doctor.diagnose(probe=FakeNetwork()))
    finally:
        os.chmod(usage, stat.S_IREAD | stat.S_IWRITE)
    config_file.write_text(config_file.read_text(encoding="utf-8") + "[measure]\nenabled = false\n", encoding="utf-8")
    assert "Mesure des tokens coupée" in text_of(doctor.diagnose(probe=FakeNetwork()))


def test_vraie_requete_locale() -> None:
    """I7 : http_status lit le vrai code, sans suivre de redirection ; port fermé → None."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302 if self.path == "/mcp" else 500)
            self.send_header("Location", "/ailleurs")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    try:
        assert doctor.http_status("127.0.0.1", server.server_port, False, 2.0) == 302
    finally:
        thread.join(5)
        server.server_close()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        free_port = probe.getsockname()[1]
    assert doctor.http_status("127.0.0.1", free_port, False, 1.0) is None


def test_version_sous_le_titre() -> None:
    """I13 : la deuxième ligne du rapport donne la version."""
    from radastra import version

    set_language("fr")
    text, _ = doctor.report([doctor.Check("ok", "x")])
    assert text.splitlines()[1] == f"Version : {version()}"
