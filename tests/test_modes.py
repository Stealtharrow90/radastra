"""Modes du serveur : réglage [server] (S3 à S5) et lancement réel de `radastra --http`."""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx2
import pytest

from radastra.config import DEFAULT_HOST, DEFAULT_PORT, ConfigError, server_settings


def test_valeurs_par_defaut() -> None:
    """S3 : section absente ou incomplète."""
    assert server_settings({}) == (DEFAULT_HOST, DEFAULT_PORT)
    assert server_settings({"port": 9000}) == (DEFAULT_HOST, 9000)
    assert server_settings({"host": "localhost"}) == ("localhost", DEFAULT_PORT)


@pytest.mark.parametrize("port", ["8765", 80, 1023, 65536, 0, -1, 8765.5, True])
def test_port_refuse(port) -> None:
    """S4 : pas un entier, ou hors de 1024 à 65535 (True est un int en Python !)."""
    with pytest.raises(ConfigError):
        server_settings({"port": port})


@pytest.mark.parametrize("port", [1024, 8765, 65535])
def test_port_accepte(port) -> None:
    assert server_settings({"port": port}) == (DEFAULT_HOST, port)


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.10", "", "LOCALHOST.evil.com", 127])
def test_adresse_refusee(host) -> None:
    """S5 : jamais d'écoute sur le réseau de la maison."""
    with pytest.raises(ConfigError):
        server_settings({"host": host})


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_adresse_locale_acceptee(host) -> None:
    assert server_settings({"host": host})[0] == host


def _free_port() -> int:
    """Demande au système un port libre, pour ne pas gêner un Radastra déjà lancé."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _environment(tmp_path: Path, port: int, remote: str) -> dict:
    """Un petit coffre et sa configuration ; renvoie l'environnement du processus."""
    vault = tmp_path / "coffre"
    note = vault / "cuisine" / "Pain.md"
    note.parent.mkdir(parents=True)
    note.write_text("---\ntitle: Pain\n---\nfarine et levain\n", encoding="utf-8")
    config = tmp_path / "config.toml"
    config.write_text(
        f'language = "en"\n[vault]\npath = "{vault.as_posix()}"\n'
        f"[server]\nport = {port}\n[remote]\n{remote}",
        encoding="utf-8",
    )
    return {**os.environ, "RADASTRA_CONFIG": str(config)}


COMMAND = [sys.executable, "-c", "import radastra; radastra.main()", "--http"]


def test_http_refuse_sans_cloudflare_access(tmp_path: Path) -> None:
    """A1 : jamais de mode HTTP sans vérification du jeton."""
    env = _environment(tmp_path, _free_port(), 'domains = ["cuisine"]\n')
    result = subprocess.run(COMMAND, env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 1
    assert "remote.team_domain" in result.stderr


def test_http_sans_jeton_refuse(tmp_path: Path) -> None:
    """S2 et A4 : le vrai `radastra --http` démarre, puis refuse une requête sans jeton."""
    port = _free_port()
    remote = (
        'domains = ["cuisine"]\n'
        'team_domain = "test.cloudflareaccess.com"\n'
        'audience = "aud-de-test"\n'
    )
    env = _environment(tmp_path, port, remote)
    process = subprocess.Popen(COMMAND, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("le serveur HTTP n'a pas démarré")
        response = httpx2.post(f"http://127.0.0.1:{port}/mcp", json={})
        assert response.status_code == 403
    finally:
        process.terminate()
        process.wait(timeout=10)
