import os
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api.auth import router as auth_router
from .api.routes import router
from .services import auth as auth_service
from .services import diagnostics
from .models.db import make_session_factory
from .llm.providers import get_provider
from .services.computer import Computer
from .services.designer import Designer
from .services.runner import Runner

FRONTEND = Path(__file__).resolve().parents[1] / "frontend" / "dist"  # npm run build


def create_app(database_url: str | None = None, workers: int | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.sessions = make_session_factory(database_url)
        app.state.auth_enabled = auth_service.has_users(app.state.sessions)  # sign-in switches on with the first account
        app.state.throttle = auth_service.Throttle(app.state.sessions)
        app.state.started_at = datetime.now(timezone.utc)
        app.state.runner = Runner(app.state.sessions, workers)
        app.state.designer = Designer()
        app.state.computer = Computer(get_provider)
        yield
        app.state.designer.shutdown()
        app.state.computer.stop()
        app.state.runner.shutdown()

    app = FastAPI(title="RealitySim Mini", lifespan=lifespan)
    # Only answer to local host names (blocks DNS-rebinding from web pages).
    hosts = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    @app.middleware("http")
    async def revalidate(request, call_next):
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-cache")  # never run stale frontend files after an update
        return response


    @app.middleware("http")
    async def block_cross_site_writes(request, call_next):
        # Another website must not be able to start or cancel work on this machine.
        # Browsers always send Origin on cross-site writes; scripts and curl send none.
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD", "OPTIONS") and origin \
                and origin.split("://", 1)[-1] != request.headers.get("host"):
            return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)
        return await call_next(request)

    @app.middleware("http")
    async def require_sign_in(request, call_next):
        request.state.user = None
        path = request.url.path
        if path.startswith("/api/"):
            if not request.app.state.auth_enabled and auth_service.has_users(request.app.state.sessions):
                request.app.state.auth_enabled = True  # another process (or a direct insert) created the first account
            request.state.user = auth_service.user_for(request.app.state.sessions, request.cookies.get(auth_service.COOKIE)) \
                if getattr(request.app.state, "sessions", None) else None
            if not request.app.state.auth_enabled and path.startswith("/api/users"):
                # while sign-in is off, the first account may only come from /api/auth/setup, never from the open endpoint
                return JSONResponse({"detail": "Create the first account with setup before managing accounts"}, status_code=403)
            if path == "/api/health":  # for load balancers and uptime checks: says only ok or degraded, so it needs no sign-in
                status = diagnostics.health(request.app)
                return JSONResponse(status, status_code=200 if status["status"] == "ok" else 503)
            if request.app.state.auth_enabled and not path.startswith("/api/auth/"):
                user = request.state.user
                if not user:
                    return JSONResponse({"detail": "Sign in required"}, status_code=401)
                if auth_service.RANK[user["role"]] < auth_service.RANK[auth_service.needed_role(request.method, path)]:
                    return JSONResponse({"detail": "Your role does not allow this"}, status_code=403)
        return await call_next(request)

    app.include_router(auth_router)
    app.include_router(router)
    if (FRONTEND / "index.html").exists():
        app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
    else:
        app.get("/")(lambda: JSONResponse({"detail": "Build the interface first: cd frontend && npm install && npm run build"},
                                          status_code=503))
    return app


app = create_app()
