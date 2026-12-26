"""Vérification du jeton Cloudflare Access (section 12), avec des clés de test.

Aucun appel à Cloudflare : les tests fabriquent leur propre paire de clés et
signent eux-mêmes de bons et de mauvais jetons.
"""

import socket
import threading
import time
from pathlib import Path

import httpx2
import jwt
import pytest
import uvicorn
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

from radastra.config import Config, ConfigError, access_settings, require_access
from radastra.remote import AccessVerifier, InvalidToken, build_http_app

TEAM = "test.cloudflareaccess.com"
AUD = "aud-de-test"
PUBLIC_HOST = "memoire.example.com"

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def token(key=KEY, **changes) -> str:
    """Un jeton comme ceux de Cloudflare ; `changes` en modifie ou retire des champs."""
    now = int(time.time())
    claims = {
        "iss": f"https://{TEAM}",
        "aud": [AUD],
        "email": "moi@example.com",
        "iat": now,
        "exp": now + 300,
    }
    claims.update(changes)
    claims = {name: value for name, value in claims.items() if value is not None}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test"})


def verifier() -> AccessVerifier:
    return AccessVerifier(TEAM, AUD, find_key=lambda _token: KEY.public_key())


# --- Vérification seule ---------------------------------------------------


def test_jeton_valide() -> None:
    """A3."""
    assert verifier().verify(token())["email"] == "moi@example.com"


def _public_pem() -> bytes:
    return KEY.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )


def _forged_none() -> str:
    """Jeton « alg: none », sans signature."""
    header = jwt.utils.base64url_encode(b'{"alg":"none","typ":"JWT"}').decode()
    now = int(time.time())
    body = f'{{"iss":"https://{TEAM}","aud":["{AUD}"],"iat":{now},"exp":{now + 300}}}'
    return f"{header}.{jwt.utils.base64url_encode(body.encode()).decode()}."


def _forged_hs256() -> str:
    """Jeton HS256 dont le « secret » est la clé publique (attaque classique)."""
    import base64
    import hashlib
    import hmac
    import json

    def encode(data: dict) -> str:
        raw = json.dumps(data, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    now = int(time.time())
    signing_input = (
        encode({"alg": "HS256", "typ": "JWT"})
        + "."
        + encode({"iss": f"https://{TEAM}", "aud": [AUD], "iat": now, "exp": now + 300})
    )
    signature = hmac.new(_public_pem(), signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{base64.urlsafe_b64encode(signature).rstrip(b'=').decode()}"


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param(lambda: token(exp=int(time.time()) - 60), id="expire"),
        pytest.param(lambda: token(aud=["autre-application"]), id="autre-aud"),
        pytest.param(lambda: token(iss="https://autre.cloudflareaccess.com"), id="autre-iss"),
        pytest.param(lambda: token(key=OTHER_KEY), id="autre-cle"),
        pytest.param(lambda: token(exp=None), id="sans-exp"),
        pytest.param(lambda: token(aud=None), id="sans-aud"),
        pytest.param(lambda: "pas-un-jeton", id="illisible"),
        pytest.param(_forged_none, id="alg-none"),
        pytest.param(_forged_hs256, id="hs256-cle-publique"),
    ],
)
def test_jeton_refuse(bad) -> None:
    """A5 et A6."""
    with pytest.raises(InvalidToken):
        verifier().verify(bad())


# --- Réglages ----------------------------------------------------------------


def test_reglages_lus() -> None:
    remote = {"team_domain": TEAM, "audience": AUD, "public_host": PUBLIC_HOST}
    assert access_settings(remote) == (TEAM, AUD, PUBLIC_HOST)
    assert access_settings({}) == ("", "", "")


@pytest.mark.parametrize(
    "remote",
    [
        {"team_domain": "https://test.cloudflareaccess.com"},
        {"team_domain": "test.cloudflareaccess.com.evil.com"},
        {"team_domain": "evil.com"},
        {"team_domain": 3},
        {"audience": " aud "},
        {"audience": ["aud"]},
        {"public_host": "https://memoire.example.com"},
        {"public_host": "memoire.example.com/mcp"},
        {"public_host": "memoire"},
    ],
)
def test_reglage_mal_forme(remote: dict) -> None:
    """A2."""
    with pytest.raises(ConfigError):
        access_settings(remote)


def test_http_exige_access(tmp_path: Path) -> None:
    """A1."""
    with pytest.raises(ConfigError):
        require_access(Config(vault_path=tmp_path, team_domain=TEAM))
    with pytest.raises(ConfigError):
        require_access(Config(vault_path=tmp_path, audience=AUD))
    require_access(Config(vault_path=tmp_path, team_domain=TEAM, audience=AUD))


# --- Serveur complet, sur un vrai port --------------------------------------


@pytest.fixture
def url(tmp_path: Path):
    """L'application du mode HTTP (garde + filtre), servie par uvicorn dans un fil."""
    for relative, body in {"cuisine/Pain.md": "farine et levain", "finances/Plan.md": "levain secret"}.items():
        path = tmp_path.joinpath(*relative.split("/"))
        path.parent.mkdir(parents=True)
        path.write_text(f"---\ntitle: {path.stem}\n---\n{body}\n", encoding="utf-8")
    config = Config(
        vault_path=tmp_path.resolve(),
        remote_domains=frozenset({"cuisine"}),
        team_domain=TEAM,
        audience=AUD,
        public_host=PUBLIC_HOST,
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(build_http_app(config, verifier()), host="127.0.0.1", port=port, log_level="error")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline:
            pytest.fail("le serveur HTTP n'a pas démarré")
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/mcp"
    server.should_exit = True
    thread.join(timeout=10)


def _client(url: str, jwt_token: str) -> Client:
    http = httpx2.AsyncClient(headers={"Cf-Access-Jwt-Assertion": jwt_token})
    return Client(streamable_http_client(url, http_client=http))


@pytest.mark.anyio
async def test_parcours_complet(url: str, tmp_path: Path) -> None:
    """S6, A3, V3, W2 et W12 : avec un bon jeton, les outils marchent, seul
    « cuisine » est servi, et une proposition atterrit dans la boîte sans être servie."""
    async with _client(url, token()) as client:
        tools = (await client.list_tools()).tools
        listing = await client.call_tool("memory_list", {})
        allowed = await client.call_tool("memory_read", {"path": "cuisine/Pain.md"})
        hidden = await client.call_tool("memory_read", {"path": "finances/Plan.md"})
        search = await client.call_tool("memory_search", {"query": "levain"})
        proposal = await client.call_tool(
            "memory_write", {"title": "Pain de seigle", "summary": "Essai : seigle", "body": "levain proposé"}
        )
        after = await client.call_tool("memory_search", {"query": "proposé"})
    names = sorted(t.name for t in tools)
    assert names == ["memory_list", "memory_neighbors", "memory_read", "memory_search", "memory_update", "memory_write"]
    assert all(t.annotations.read_only_hint for t in tools if t.name not in ("memory_update", "memory_write"))
    written = list((tmp_path / "_a_valider").glob("* Pain de seigle.md"))
    assert len(written) == 1 and written[0].name in proposal.content[0].text
    assert "Pain de seigle" not in after.content[0].text
    assert "levain" in allowed.content[0].text
    for result in (listing, hidden, search):
        assert "secret" not in result.content[0].text
    assert "finances" not in listing.content[0].text + search.content[0].text


@pytest.mark.parametrize(
    "headers",
    [
        pytest.param({}, id="sans-jeton"),
        pytest.param({"Cf-Access-Jwt-Assertion": ""}, id="jeton-vide"),
        pytest.param({"Cf-Access-Jwt-Assertion": "pas-un-jeton"}, id="illisible"),
    ],
)
def test_refus_403(url: str, headers: dict) -> None:
    """A4 et A5 : refus avant tout traitement MCP."""
    response = httpx2.post(url, headers=headers, json={})
    assert response.status_code == 403


def _initialize(url: str, host: str) -> int:
    """Statut d'une requête MCP d'ouverture avec un bon jeton et le nom d'hôte donné."""
    message = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
    }
    headers = {
        "Host": host,
        "Cf-Access-Jwt-Assertion": token(),
        "Accept": "application/json, text/event-stream",
    }
    return httpx2.post(url, headers=headers, json=message).status_code


def test_adresse_publique_acceptee(url: str) -> None:
    """A8 : le nom d'hôte relayé par le tunnel passe la protection « DNS rebinding »."""
    assert _initialize(url, PUBLIC_HOST) == 200


def test_autre_nom_d_hote_refuse(url: str) -> None:
    """A8 : un nom d'hôte inconnu reste refusé, même avec un bon jeton."""
    assert _initialize(url, "evil.example.com") != 200
