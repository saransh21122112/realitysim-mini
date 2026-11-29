import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api.routes import router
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
        app.state.runner = Runner(app.state.sessions, workers)
        app.state.designer = Designer()
        app.state.computer = Computer(get_provider)
        yield
        app.state.designer.shutdown()
        app.state.computer.stop()
        app.state.runner.shutdown()

    app = FastAPI(title="RealitySim Mini", lifespan=lifespan)
    # No auth: only answer to local host names (blocks DNS-rebinding from web pages).
    hosts = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    @app.middleware("http")
    async def revalidate(request, call_next):
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-cache")  # never run stale frontend files after an update
        return response


    @app.middleware("http")
    async def block_cross_site_writes(request, call_next):
        # No auth: another website must not be able to start or cancel work on this machine.
        # Browsers always send Origin on cross-site writes; scripts and curl send none.
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD", "OPTIONS") and origin \
                and origin.split("://", 1)[-1] != request.headers.get("host"):
            return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)
        return await call_next(request)

    app.include_router(router)
    if (FRONTEND / "index.html").exists():
        app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
    else:
        app.get("/")(lambda: JSONResponse({"detail": "Build the interface first: cd frontend && npm install && npm run build"},
                                          status_code=503))
    return app


app = create_app()
