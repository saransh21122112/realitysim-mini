import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api.routes import router
from .models.db import make_session_factory
from .services.runner import Runner

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"


def create_app(database_url: str | None = None, workers: int | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.sessions = make_session_factory(database_url)
        app.state.runner = Runner(app.state.sessions, workers)
        yield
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

    app.include_router(router)
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
    return app


app = create_app()
