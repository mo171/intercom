"""
The FastAPI app: MovinMind as an HTTP service.

    uv run uvicorn app.api.main:app --reload      then open http://localhost:8000/docs

create_app() puts the pieces together:

    lifespan      build the services once at startup (graph, database, model client)
    middleware    give every request an id (X-Request-ID) and a log line
    errors        every failure → one JSON shape (errors.py)
    routes        /health (open) · /auth/token (an API key → a token)
                  · /chat, /ingest, /me (signed in)
"""

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request

from app import __version__
from app.api.deps import current_user
from app.api.errors import add_error_handlers
from app.api.routes import auth, chat, health, ingest
from app.api.services import Services, build_services
from app.config import get_settings
from app.observability import logs, setup_logging

log = logging.getLogger("movinmind.api")


def create_app(services: Services | None = None) -> FastAPI:
    """Build the app. Tests pass ready-made services (fake LLM); the server builds real ones."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Runs once, before the first request: everything expensive is built here.
        if services is None:  # the real server (tests hand in their own services)
            settings = get_settings()
            setup_logging(settings)
            app.state.services = build_services(settings)
        else:
            app.state.services = services
        yield
        close = getattr(app.state.services.store, "close", None)
        if close is not None:
            close()  # the database connections

    app = FastAPI(
        title="MovinMind API",
        version=__version__,
        description="Chat with your documents. Answers stream as Server-Sent Events.",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def observe(request: Request, call_next):
        # Keep the caller's id if it sent one, so one id follows a request across services.
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        request.state.request_id = rid
        token = logs.request_id.set(rid)  # every log line of this request carries the id
        start = time.perf_counter()
        try:
            response = await call_next(request)
            ms = (time.perf_counter() - start) * 1000  # streams: until the first byte
            log.info("%s %s %d %.0fms", request.method, request.url.path,
                     response.status_code, ms,
                     extra={"user": getattr(request.state, "user", None) or "-",
                            "status": response.status_code, "ms": round(ms)})
        finally:
            logs.request_id.reset(token)
        response.headers["X-Request-ID"] = rid
        return response

    add_error_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router)  # checks the API key itself, to hand out tokens
    protected = [Depends(current_user)]  # signed in (AUTH=off: API_KEY)
    app.include_router(chat.router, dependencies=protected)
    app.include_router(ingest.router, dependencies=protected)
    return app


app = create_app()  # what `uvicorn app.api.main:app` and `fastapi dev` look for
