"""What this instance is running on. Everything here is safe to show an admin: never a token, password or connection secret."""
import platform
import time
from datetime import datetime, timezone

from sqlalchemy import func, select, text

from ..models.db import AuditEvent, Experiment, LoginSession, User


def database_summary(sessions) -> dict:
    """Kind and place of the database, plus whether it answers and how fast. The URL is rendered without secrets, and Turso's
    token travels outside the URL, so it can never appear here."""
    url = sessions.kw["bind"].url
    if "libsql" in url.drivername:
        kind, where = "Turso (libSQL)", url.host
    else:
        kind, where = "Local SQLite file", (url.database or "").rsplit("/", 1)[-1] or "in memory"
    started = time.perf_counter()
    try:
        with sessions() as s:
            s.execute(text("select 1"))
        ok = True
    except Exception:  # any failure means "not reachable"; the reason may contain a host, so it is not echoed
        ok = False
    return {"kind": kind, "where": where, "reachable": ok, "latency_ms": round((time.perf_counter() - started) * 1000, 1)}


def health(app) -> dict:
    return {"status": "ok" if database_summary(app.state.sessions)["reachable"] else "degraded"}


def snapshot(app) -> dict:
    sessions, runner = app.state.sessions, app.state.runner
    database = database_summary(sessions)
    counts, roles = {}, {}
    if database["reachable"]:
        now = datetime.now(timezone.utc)
        with sessions() as s:
            counts = {"experiments": s.scalar(select(func.count()).select_from(Experiment)),
                      "audit_events": s.scalar(select(func.count()).select_from(AuditEvent)),
                      "users": s.scalar(select(func.count()).select_from(User)),
                      "signed_in_sessions": s.scalar(select(func.count()).select_from(LoginSession).where(LoginSession.expires_at > now))}
            roles = dict(s.execute(select(User.role, func.count()).where(User.disabled.is_(False)).group_by(User.role)).all())
    with runner.lock:
        running = sum(1 for state in runner.live.values() if state["status"] in ("queued", "running"))
    started = app.state.started_at
    return {"started_at": started.isoformat(), "uptime_s": round((datetime.now(timezone.utc) - started).total_seconds()),
            "python": platform.python_version(), "platform": platform.platform(terse=True),
            "database": database, "counts": counts,
            "runner": {"workers": runner.workers, "experiments_in_progress": running},
            "auth": {"enabled": app.state.auth_enabled, "active_accounts_by_role": roles}}
