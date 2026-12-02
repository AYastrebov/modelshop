"""Access control: the bearer token, a browser session cookie, and signed tickets.

The token gates everything that writes or executes. Reading is open when
MODELSHOP_PUBLIC_READ is on; otherwise it needs the token, or the session cookie
that the web UI gets by logging in with the token.
"""
from __future__ import annotations

import hashlib
import hmac
import time

from fastapi import Header, HTTPException, Request

from .config import settings

TICKET_TTL = 12 * 3600
SESSION_TTL = 30 * 24 * 3600
COOKIE = "modelshop_session"


def token_ok(authorization: str | None) -> bool:
    if not settings.auth_required:
        return True
    scheme, _, value = (authorization or "").partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(value.strip(), settings.token)


def require_token(authorization: str | None = Header(None)) -> None:
    if not token_ok(authorization):
        raise HTTPException(401, "missing or wrong bearer token",
                            headers={"WWW-Authenticate": "Bearer"})


def _sign(scope: str, expires: int) -> str:
    key = (settings.token or "modelshop-open").encode()
    return hmac.new(key, f"{scope}:{expires}".encode(), hashlib.sha256).hexdigest()[:32]


def _make(scope: str, ttl: int) -> str:
    expires = int(time.time()) + ttl
    return f"{expires}-{_sign(scope, expires)}"


def _valid(scope: str, value: str | None) -> bool:
    expires, _, signature = (value or "").partition("-")
    if not expires.isdigit() or int(expires) < time.time():
        return False
    return hmac.compare_digest(signature, _sign(scope, int(expires)))


# Scopes cannot collide: project slugs contain no "/".
def make_ticket(slug: str, purpose: str = "upload") -> str:
    """A ticket lets its holder upload into ("upload") or download from ("download") one project."""
    return _make(f"{purpose}/{slug}", TICKET_TTL)


def ticket_ok(slug: str, ticket: str, purpose: str = "upload") -> bool:
    return _valid(f"{purpose}/{slug}", ticket)


def make_session() -> str:
    return _make("session/", SESSION_TTL)


def read_ok(request: Request) -> bool:
    if settings.public_read or not settings.auth_required:
        return True
    return token_ok(request.headers.get("authorization")) \
        or _valid("session/", request.cookies.get(COOKIE))


def require_read(request: Request) -> None:
    if not read_ok(request):
        raise HTTPException(401, "sign in with the access token to view projects")
