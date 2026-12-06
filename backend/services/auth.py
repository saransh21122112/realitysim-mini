"""Local username and password sign-in. Standard library only: scrypt hashes, random session tokens."""
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select

from ..models.db import LoginFailure, LoginSession, User

ROLES = ("viewer", "analyst", "admin")
RANK = {role: i for i, role in enumerate(ROLES)}
COOKIE = "rs_session"
SESSION_HOURS = 12
_N, _R, _P = 2 ** 14, 8, 1
_DUMMY = None


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    """Always does the same work, so a missing user cannot be told apart from a wrong password by timing."""
    global _DUMMY
    _DUMMY = _DUMMY or hash_password("not-a-real-password")
    try:
        _, n, r, p, salt, digest = (stored or _DUMMY).split("$")
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(got, bytes.fromhex(digest)) and stored is not None
    except (ValueError, TypeError):
        return False


def needed_role(method: str, path: str) -> str:
    """Admin: accounts, audit history, diagnostics and anything permanent (delete). Analyst: anything else that changes or starts something. Viewer: reading."""
    if path.startswith("/api/users") or path in ("/api/audit", "/api/diagnostics"):
        return "admin"
    if method == "DELETE":  # nothing can be un-deleted
        return "admin"
    return "viewer" if method in ("GET", "HEAD") else "analyst"


def has_users(sessions) -> bool:
    with sessions() as s:
        return bool(s.scalar(select(func.count()).select_from(User)))


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(sessions, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    with sessions.begin() as s:
        s.execute(delete(LoginSession).where(LoginSession.expires_at < datetime.now(timezone.utc)))
        s.add(LoginSession(token_hash=_hash(token), user_id=user_id,
                           expires_at=datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)))
    return token


def end_session(sessions, token: str | None) -> None:
    if token:
        with sessions.begin() as s:
            s.execute(delete(LoginSession).where(LoginSession.token_hash == _hash(token)))


def user_for(sessions, token: str | None) -> dict | None:
    if not token:
        return None
    with sessions() as s:
        row = s.get(LoginSession, _hash(token))
        if not row or row.expires_at.replace(tzinfo=row.expires_at.tzinfo or timezone.utc) < datetime.now(timezone.utc):
            return None
        user = s.get(User, row.user_id)
    if not user or user.disabled:
        return None
    return {"id": user.id, "username": user.username, "role": user.role}


class Throttle:
    """Five attempts in five minutes, then locked. The attempt is recorded BEFORE the password is checked and counted afterwards,
    so a burst of simultaneous guesses cannot all slip past a check made before any of them was counted. A correct password
    clears the record. Stored in the database, so a restart does not reset it.

    Keys are namespaced by the caller ("login:" or "password:"), so attacker-chosen usernames cannot collide with another counter."""
    def __init__(self, sessions, limit=5, window=300):
        self.sessions, self.limit, self.window = sessions, limit, timedelta(seconds=window)

    def _since(self):
        return datetime.now(timezone.utc) - self.window

    def attempt(self, key: str) -> bool:
        """Record one attempt. Returns False (and records nothing) when the key is already over its limit."""
        key = key[:120]
        with self.sessions.begin() as s:
            s.execute(delete(LoginFailure).where(LoginFailure.at < self._since()))
            row = LoginFailure(username=key)
            s.add(row)
            s.flush()
            n = s.scalar(select(func.count()).select_from(LoginFailure).where(LoginFailure.username == key, LoginFailure.at > self._since()))
            if n > self.limit:
                s.delete(row)
                return False
        return True

    def clear(self, key: str) -> None:
        with self.sessions.begin() as s:
            s.execute(delete(LoginFailure).where(LoginFailure.username == key[:120]))


def over_https(request) -> bool:
    """True when the browser reached us over HTTPS, directly or (only if TRUST_PROXY=1) through a proxy that says so."""
    if request.url.scheme == "https":
        return True
    return os.environ.get("TRUST_PROXY") == "1" and request.headers.get("x-forwarded-proto", "").lower() == "https"
