"""
The FastAPI app: MovinMind as an HTTP service.

    uv run uvicorn app.api.main:app --reload

create_app() puts the pieces together:

    lifespan      build the services once at startup (graph, database, model client)
    middleware    give every request an id (X-Request-ID) and a log line
    errors        every failure → one JSON shape (errors.py)
    routes        /health (open) · /v1/answer, /v1/ingest (with a pass signed by the website)
"""

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from app import __version__
from app.api.errors import add_error_handlers
from app.api.routes import answer, health, ingest
from app.api.services import Services, build_services
from app.auth.passes import REQUEST_ID
from app.config import get_settings
from app.observability import logs, setup_logging
from app.observability.tracing import start_recording

log = logging.getLogger("movinmind.api")


def create_app(services: Services | None = None) -> FastAPI:
    """Build the app. Tests pass ready-made services (fake LLM); the server builds real ones."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Runs once, before the first request: everything expensive is built here.
        recorder = None
        if services is None:  # the real server (tests hand in their own services)
            settings = get_settings()
            setup_logging(settings)
            app.state.services = build_services(settings)
            recorder = start_recording(settings, "chats")
        else:
            app.state.services = services
        yield
        close = getattr(app.state.services.store, "close", None)
        if close is not None:
            close()  # the database connections
        if recorder is not None:
            recorder.stop()

    app = FastAPI(
        title="MovinDesk answers",
        version=__version__,
        description="Answers a business's visitors from its own documents.",
        lifespan=lifespan,
        # No public description of a private service
        docs_url=None, redoc_url=None, openapi_url=None,
    )

    @app.middleware("http")
    async def observe(request: Request, call_next):
        # Keep the caller's id if it sent one, so one id follows a request across services.
        sent = request.headers.get("X-Request-ID", "")
        rid = sent if REQUEST_ID.match(sent) else uuid.uuid4().hex[:12]
        request.state.request_id = rid
        token = logs.request_id.set(rid)  # every log line of this request carries the id
        start = time.perf_counter()
        try:
            response = await call_next(request)
            ms = (time.perf_counter() - start) * 1000  # streams: until the first byte
            log.info("%s %s %d %.0fms", request.method, request.url.path,
                     response.status_code, ms,
                     extra={"status": response.status_code, "ms": round(ms)})
        finally:
            logs.request_id.reset(token)
        response.headers["X-Request-ID"] = rid
        return response

    add_error_handlers(app)
    app.include_router(health.router)
    # Each of these routes takes a pass made for it (deps.py)
    serve = services.settings.serve if services else get_settings().serve
    if serve in ("all", "answer"):
        app.include_router(answer.router)
    if serve in ("all", "ingest"):
        app.include_router(ingest.router)
    return app


app = create_app()  # what `uvicorn app.api.main:app` and `fastapi dev` look for
