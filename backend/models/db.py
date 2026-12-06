"""Storage. Portable SQLAlchemy types only, so DATABASE_URL can point at PostgreSQL later (untested)."""
import os
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import JSON, DateTime, Float, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def utcnow():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Experiment(Base):
    __tablename__ = "experiments"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    scenario_id: Mapped[str] = mapped_column(String(80), index=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    config: Mapped[dict] = mapped_column(JSON)
    results: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_runs: Mapped[int] = mapped_column(Integer, default=0)   # strategy-runs executed
    elapsed_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditEvent(Base):
    """Append-only history of decisions people made through the app. There are no accounts yet, so every actor is the local instance."""
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    actor: Mapped[str] = mapped_column(String(60), default="local instance")
    action: Mapped[str] = mapped_column(String(40), index=True)
    subject_id: Mapped[str] = mapped_column(String(80))
    summary: Mapped[str] = mapped_column(String(300))
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(10))  # viewer | analyst | admin
    disabled: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LoginSession(Base):
    """Only a hash of the cookie token is stored, so a copy of the database cannot be used to sign in."""
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginFailure(Base):
    """One row per wrong password, so the lockout survives a restart. Cleared on a successful sign-in."""
    __tablename__ = "login_failures"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(120), index=True)  # a namespaced key such as "login:ada"
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


def database_target(url: str | None = None) -> tuple[str, dict]:
    """Which database to open. An explicit URL wins, then DATABASE_URL, then Turso, then the local SQLite file.

    Turso is opt-in through REALITYSIM_TURSO_URL and REALITYSIM_TURSO_TOKEN. The names are deliberately specific: other tools
    use TURSO_DATABASE_URL, and this app must never write its tables into a database that belongs to another project.
    """
    url = url or os.environ.get("DATABASE_URL")
    if url:
        return url, ({"check_same_thread": False} if url.startswith("sqlite:") else {})
    if turso := os.environ.get("REALITYSIM_TURSO_URL"):
        host = turso.removeprefix("libsql://").removeprefix("https://").rstrip("/")
        return f"sqlite+libsql://{host}?secure=true", {"auth_token": os.environ.get("REALITYSIM_TURSO_TOKEN", "")}
    return f"sqlite:///{Path(__file__).resolve().parents[2] / 'data' / 'realitysim.db'}", {"check_same_thread": False}


def make_session_factory(url: str | None = None):
    url, connect_args = database_target(url)
    try:
        engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True)
    except ModuleNotFoundError as exc:  # sqlalchemy-libsql is optional: it has no build for every Python version
        raise RuntimeError("Turso needs the libSQL driver: uv pip install sqlalchemy-libsql (Python 3.13 or older)") from exc
    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)
