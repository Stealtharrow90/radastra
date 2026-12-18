"""Mode HTTP de Radastra : accès à distance derrière Cloudflare Access.

Chaîne d'une requête : claude.ai → Cloudflare Access (connexion OAuth) →
tunnel → ce serveur, sur l'adresse locale. Ici, deux protections s'ajoutent
à celles de Cloudflare :
1. le garde (AccessGuard) vérifie le jeton signé transmis par Access (section 12) ;
2. la protection « DNS rebinding » du SDK n'accepte que les noms d'hôte prévus (A8).
Le filtre des domaines visibles (section 11) s'applique ensuite dans vault.py.
"""

import time
from collections import deque
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import jwt
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from radastra.config import Config, require_access
from radastra.i18n import t
from radastra.server import build_server

# En-tête où Cloudflare Access place le jeton (recommandé plutôt que le cookie).
TOKEN_HEADER = b"cf-access-jwt-assertion"

# Durée de garde des clés publiques en cache, en secondes. Cloudflare les
# change toutes les 6 semaines et garde l'ancienne valable 7 jours.
KEYS_CACHE_SECONDS = 3600

# Fonction qui, pour un jeton, renvoie la clé publique qui doit l'avoir signé.
KeyFinder = Callable[[str], Any]


class InvalidToken(Exception):
    """Jeton absent, mal formé, expiré ou mal signé ; jamais de détail au client."""


class AccessVerifier:
    """Vérifie un jeton Cloudflare Access (cas A3, A5 à A7)."""

    def __init__(self, team_domain: str, audience: str, find_key: KeyFinder | None = None):
        self.issuer = f"https://{team_domain}"
        self.audience = audience
        if find_key is None:
            # Clés téléchargées depuis l'espace Cloudflare, puis gardées en cache (A7).
            client = jwt.PyJWKClient(
                f"{self.issuer}/cdn-cgi/access/certs", cache_keys=True, lifespan=KEYS_CACHE_SECONDS
            )
            find_key = lambda token: client.get_signing_key_from_jwt(token).key  # noqa: E731
        self.find_key = find_key

    def verify(self, token: str) -> dict:
        """Renvoie le contenu du jeton s'il est valide ; lève InvalidToken sinon."""
        try:
            return jwt.decode(
                token,
                self.find_key(token),
                algorithms=["RS256"],  # A6 : ni « none » ni HS256
                audience=self.audience,
                issuer=self.issuer,
                options={"require": ["exp", "iat", "iss", "aud"]},
            )
        except (jwt.PyJWTError, ValueError, KeyError) as error:
            raise InvalidToken from error


class RateLimiter:
    """Fenêtre glissante : au plus `limit` requêtes acceptées par `window` secondes (section 16).

    Les heures des requêtes acceptées sont gardées dans une file ; celles qui
    ont plus de `window` secondes sont retirées à chaque appel (Q3). Une
    requête refusée n'est pas ajoutée (Q4).
    """

    def __init__(self, limit: int, window: float = 60.0, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.window = window
        self.clock = clock
        self.accepted: deque[float] = deque()

    def allow(self) -> bool:
        now = self.clock()
        while self.accepted and now - self.accepted[0] >= self.window:
            self.accepted.popleft()
        if len(self.accepted) >= self.limit:
            return False
        self.accepted.append(now)
        return True


class AccessGuard:
    """Intercale la limite de débit, puis la vérification du jeton, devant l'application MCP.

    Seules les requêtes HTTP sont contrôlées ; les messages internes du serveur
    (démarrage et arrêt, type « lifespan ») passent tels quels.
    """

    def __init__(self, app: ASGIApp, verifier: AccessVerifier, limiter: RateLimiter):
        self.app = app
        self.verifier = verifier
        self.limiter = limiter

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            # Q2 : avant le jeton, pour qu'un déluge de requêtes ne coûte presque rien.
            if not self.limiter.allow():
                response = PlainTextResponse(
                    t("remote.too_many_requests"),
                    status_code=429,
                    headers={"Retry-After": str(int(self.limiter.window))},
                )
                await response(scope, receive, send)
                return
            token = dict(scope["headers"]).get(TOKEN_HEADER, b"").decode("latin-1")
            try:
                if not token:
                    raise InvalidToken
                self.verifier.verify(token)
            except InvalidToken:
                await PlainTextResponse(t("remote.forbidden"), status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


def allowed_hosts(config: Config) -> TransportSecuritySettings:
    """Noms d'hôte acceptés : les adresses locales, plus l'adresse publique du tunnel (A8)."""
    hosts = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
    origins = ["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"]
    if config.public_host:
        hosts += [config.public_host, f"{config.public_host}:*"]
        origins.append(f"https://{config.public_host}")
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True, allowed_hosts=hosts, allowed_origins=origins
    )


def build_http_app(
    config: Config, verifier: AccessVerifier, limiter: RateLimiter | None = None
) -> ASGIApp:
    """L'application complète du mode HTTP : garde, puis serveur MCP filtré.

    Séparée de run_http() pour que les tests la fassent tourner avec leurs
    propres clés, sans appeler Cloudflare.
    """
    # Mode distant : seuls les domaines de [remote] sont servis (V2, V3).
    config = replace(config, visible_domains=config.remote_domains)
    app = build_server(config, proposals=True).streamable_http_app(
        transport_security=allowed_hosts(config), host=config.host
    )
    return AccessGuard(app, verifier, limiter or RateLimiter(config.rate_limit))


def run_http(config: Config) -> None:
    """Lance le mode HTTP ; lève ConfigError si Cloudflare Access n'est pas réglé (A1)."""
    import uvicorn

    require_access(config)
    verifier = AccessVerifier(config.team_domain, config.audience)
    uvicorn.run(build_http_app(config, verifier), host=config.host, port=config.port)
