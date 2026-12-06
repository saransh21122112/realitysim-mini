import re

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select

from ..models.db import LoginSession, User
from ..services import auth as svc
from ..services.audit import record

router = APIRouter()
NAME = re.compile(r"^[a-z0-9_.-]{3,40}$")


class Credentials(BaseModel):
    username: str = Field(max_length=60)
    password: str = Field(max_length=200)

    @field_validator("username")
    @classmethod
    def lower(cls, v):
        return v.strip().lower()


class NewUser(Credentials):
    role: str = "analyst"


class PasswordChange(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(max_length=200)


class UserPatch(BaseModel):
    role: str | None = None
    disabled: bool | None = None
    password: str | None = Field(default=None, max_length=200)


def who(request: Request) -> str:
    user = getattr(request.state, "user", None)
    return user["username"] if user else "local instance"


def check_new(username: str, password: str, role: str) -> None:
    if not NAME.match(username):
        raise HTTPException(422, "Username: 3 to 40 letters, digits, dots, dashes or underscores")
    if len(password) < 10:
        raise HTTPException(422, "Password must be at least 10 characters")
    if role not in svc.ROLES:
        raise HTTPException(422, f"Role must be one of {list(svc.ROLES)}")


def public(u: User) -> dict:
    return {"id": u.id, "username": u.username, "role": u.role, "disabled": u.disabled, "created_at": u.created_at.isoformat()}


def sign_in(response: Response, request: Request, user_id: int) -> None:
    token = svc.start_session(request.app.state.sessions, user_id)
    response.set_cookie(svc.COOKIE, token, max_age=svc.SESSION_HOURS * 3600, httponly=True, samesite="lax",
                        secure=svc.over_https(request), path="/")


@router.get("/api/auth/me")
def me(request: Request):
    return {"auth_enabled": request.app.state.auth_enabled, "setup_needed": not request.app.state.auth_enabled,
            "user": getattr(request.state, "user", None)}


@router.post("/api/auth/setup", status_code=201)
def setup(body: Credentials, request: Request, response: Response):
    """Creates the first account, an admin, and only while there are no accounts. Turns sign-in on for everyone."""
    check_new(body.username, body.password, "admin")
    with request.app.state.sessions.begin() as s:
        if s.scalar(select(func.count()).select_from(User)):
            raise HTTPException(409, "Setup is already done")
        user = User(username=body.username, password_hash=svc.hash_password(body.password), role="admin")
        s.add(user)
        s.flush()
        uid = user.id
    request.app.state.auth_enabled = True
    record(request.app.state.sessions, "user.created", body.username, f"Created the first account “{body.username}” (admin); sign-in is now required",
           actor=body.username)
    sign_in(response, request, uid)
    return {"username": body.username, "role": "admin"}


@router.post("/api/auth/login")
def login(body: Credentials, request: Request, response: Response):
    throttle, key = request.app.state.throttle, f"login:{body.username}"
    if not throttle.attempt(key):  # counted before the password is checked, so simultaneous guesses cannot beat the limit
        raise HTTPException(429, "Too many failed attempts. Try again in a few minutes.")
    with request.app.state.sessions() as s:
        user = s.scalar(select(User).where(User.username == body.username))
    ok = svc.verify_password(body.password, user.password_hash if user else None) and bool(user) and not user.disabled
    if not ok:
        record(request.app.state.sessions, "auth.login_failed", body.username[:80], f"Failed sign-in for “{body.username[:40]}”", actor=body.username[:40])
        raise HTTPException(401, "Incorrect username or password")
    throttle.clear(key)
    sign_in(response, request, user.id)
    record(request.app.state.sessions, "auth.login", user.username, f"“{user.username}” signed in", actor=user.username)
    return {"username": user.username, "role": user.role}


@router.post("/api/auth/logout")
def logout(request: Request, response: Response):
    svc.end_session(request.app.state.sessions, request.cookies.get(svc.COOKIE))
    response.delete_cookie(svc.COOKIE, path="/")
    return {"signed_out": True}


@router.post("/api/auth/password")
def change_password(body: PasswordChange, request: Request, response: Response):
    """Anyone signed in can change their own password. Other sessions end; this one continues on a fresh cookie."""
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(401, "Sign in required")
    throttle, key = request.app.state.throttle, f"password:{user['username']}"
    if not throttle.attempt(key):
        raise HTTPException(429, "Too many failed attempts. Try again in a few minutes.")
    with request.app.state.sessions.begin() as s:
        row = s.get(User, user["id"])
        if not svc.verify_password(body.current, row.password_hash):
            raise HTTPException(403, "Your current password is not right")
        if len(body.new) < 10:
            raise HTTPException(422, "Password must be at least 10 characters")
        if body.new == body.current:
            raise HTTPException(422, "Choose a different password")
        row.password_hash = svc.hash_password(body.new)
        s.execute(delete(LoginSession).where(LoginSession.user_id == row.id))
    throttle.clear(key)
    sign_in(response, request, user["id"])
    record(request.app.state.sessions, "user.updated", user["username"], f"“{user['username']}” changed their own password", actor=user["username"])
    return {"changed": True}


@router.get("/api/users")
def list_users(request: Request):
    with request.app.state.sessions() as s:
        return [public(u) for u in s.scalars(select(User).order_by(User.id))]


@router.post("/api/users", status_code=201)
def create_user(body: NewUser, request: Request):
    check_new(body.username, body.password, body.role)
    with request.app.state.sessions.begin() as s:
        if s.scalar(select(User).where(User.username == body.username)):
            raise HTTPException(409, "That username is taken")
        s.add(User(username=body.username, password_hash=svc.hash_password(body.password), role=body.role))
    request.app.state.auth_enabled = True  # defence in depth: once any account exists, sign-in is on
    record(request.app.state.sessions, "user.created", body.username, f"Created account “{body.username}” as {body.role}", actor=who(request))
    return {"username": body.username, "role": body.role}


@router.patch("/api/users/{user_id}")
def update_user(user_id: int, body: UserPatch, request: Request):
    changes = []
    with request.app.state.sessions.begin() as s:
        user = s.get(User, user_id)
        if not user:
            raise HTTPException(404, "No such account")
        if body.role is not None:
            if body.role not in svc.ROLES:
                raise HTTPException(422, f"Role must be one of {list(svc.ROLES)}")
            user.role = body.role
            changes.append(f"role to {body.role}")
        if body.disabled is not None:
            user.disabled = body.disabled
            changes.append("disabled" if body.disabled else "enabled")
        if body.password is not None:
            if len(body.password) < 10:
                raise HTTPException(422, "Password must be at least 10 characters")
            user.password_hash = svc.hash_password(body.password)
            changes.append("password reset")
        s.flush()
        admins = s.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.disabled.is_(False)))
        if not admins:
            raise HTTPException(409, "There must always be one active admin")
        if user.disabled or body.password is not None or body.role is not None:
            s.execute(delete(LoginSession).where(LoginSession.user_id == user.id))  # changed access means signing in again
        name = user.username
    record(request.app.state.sessions, "user.updated", name, f"Changed account “{name}”: {', '.join(changes) or 'nothing'}", actor=who(request))
    return {"updated": True}
