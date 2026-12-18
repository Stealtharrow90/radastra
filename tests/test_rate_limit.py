"""Limite de débit du mode HTTP (section 16, Q1 à Q6)."""

import asyncio

import pytest

from radastra.config import DEFAULT_RATE_LIMIT, ConfigError, rate_limit_setting
from radastra.remote import AccessGuard, InvalidToken, RateLimiter


class FakeClock:
    """Horloge réglée à la main : les tests n'attendent jamais une vraie minute."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_sous_le_plafond() -> None:
    """Q1."""
    limiter = RateLimiter(3, clock=FakeClock())
    assert [limiter.allow() for _ in range(3)] == [True, True, True]


def test_au_dela_du_plafond() -> None:
    """Q2 (côté compteur)."""
    limiter = RateLimiter(3, clock=FakeClock())
    for _ in range(3):
        limiter.allow()
    assert limiter.allow() is False


def test_fenetre_glissante() -> None:
    """Q3 : chaque requête libère sa place 60 s après elle, pas toutes d'un coup."""
    clock = FakeClock()
    limiter = RateLimiter(2, clock=clock)
    assert limiter.allow()  # t = 1000
    clock.now = 1030
    assert limiter.allow()  # t = 1030
    clock.now = 1059.9
    assert not limiter.allow()  # la première a 59,9 s : encore comptée
    clock.now = 1060
    assert limiter.allow()  # la première sort de la fenêtre, une place se libère
    assert not limiter.allow()  # celle de 1030 occupe toujours la sienne


def test_refus_non_comptes() -> None:
    """Q4 : des refus en rafale ne prolongent pas le blocage."""
    clock = FakeClock()
    limiter = RateLimiter(1, clock=clock)
    assert limiter.allow()
    for second in range(1, 60):
        clock.now = 1000 + second
        assert not limiter.allow()
    clock.now = 1060
    assert limiter.allow()


@pytest.mark.parametrize("value", ["60", 60.0, True, False, 0, -5, 10_001, None, [60]])
def test_reglage_refuse(value) -> None:
    """Q5."""
    with pytest.raises(ConfigError):
        rate_limit_setting({"rate_limit": value})


@pytest.mark.parametrize("value", [1, 60, 10_000])
def test_reglage_accepte(value: int) -> None:
    assert rate_limit_setting({"rate_limit": value}) == value


def test_valeur_par_defaut() -> None:
    assert rate_limit_setting({}) == DEFAULT_RATE_LIMIT == 60


# --- Le garde complet, appelé directement comme le ferait uvicorn ---------------


class CountingVerifier:
    """Vérificateur qui refuse tout et compte ses appels."""

    def __init__(self) -> None:
        self.calls = 0

    def verify(self, token: str) -> dict:
        self.calls += 1
        raise InvalidToken


async def app_never_called(scope, receive, send) -> None:
    raise AssertionError("l'application MCP ne doit pas être atteinte")


async def lifespan_app(scope, receive, send) -> None:
    await send({"type": "lifespan.startup.complete"})


def call(guard: AccessGuard, scope_type: str = "http") -> tuple[int | None, dict[str, str], list[dict]]:
    """Envoie une requête au garde ; renvoie (statut, en-têtes, messages envoyés)."""
    messages: list[dict] = []
    scope = {"type": scope_type, "method": "POST", "path": "/mcp", "headers": [(b"cf-access-jwt-assertion", b"x")]}

    async def receive() -> dict:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict) -> None:
        messages.append(message)

    asyncio.run(guard(scope, receive, send))
    start = next((m for m in messages if m["type"] == "http.response.start"), None)
    if start is None:
        return None, {}, messages
    headers = {k.decode().lower(): v.decode() for k, v in start["headers"]}
    return start["status"], headers, messages


def test_garde_429_avant_le_jeton() -> None:
    """Q2 : au-delà du plafond, 429 + Retry-After, sans même regarder le jeton."""
    verifier = CountingVerifier()
    guard = AccessGuard(app_never_called, verifier, RateLimiter(2, clock=FakeClock()))
    assert call(guard)[0] == 403
    assert call(guard)[0] == 403
    status, headers, _ = call(guard)
    assert status == 429
    assert headers["retry-after"] == "60"
    assert verifier.calls == 2  # la troisième requête n'a pas atteint le vérificateur


def test_lifespan_jamais_limite() -> None:
    """Q6 (côté serveur) : démarrage et arrêt passent même plafond atteint."""
    limiter = RateLimiter(1, clock=FakeClock())
    limiter.allow()
    guard = AccessGuard(lifespan_app, CountingVerifier(), limiter)
    _, _, messages = call(guard, scope_type="lifespan")
    assert messages == [{"type": "lifespan.startup.complete"}]
