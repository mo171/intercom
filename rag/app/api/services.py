"""
Services: what the API does, with no HTTP in sight.

    routes  ──►  services  ──►  providers
    (HTTP)       (the work)     (Gemini, the database, the bucket)

A route is handed its service (deps.py), and a service is handed its providers
(assemble). So the tests run the whole API on a fake model and an in-memory store.

Every method that reads or changes data takes the USER (None = AUTH=off). What a user may
see is decided in one place: app/auth/access.py.
"""

import logging
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from uuid import UUID

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage

from app.api.errors import ApiError
from app.api.schemas import (
    ChatRequest,
    ChatResponse,
    CitationOut,
    IngestResult,
    SourceOut,
    StepOut,
    UsageOut,
    UserOut,
)
from app.auth import User, UserStore, require_admin, scope_of
from app.config import Settings
from app.generation.streaming import stream_graph
from app.graph.builder import graph_from_settings
from app.guardrails import OutputGuard
from app.ingestion.indexer import Indexer, SourceNotFound
from app.ingestion.metadata import source_label
from app.ingestion.pipeline import index_version, model_version
from app.observability import logs, new_request_id
from app.providers.embeddings import get_embeddings
from app.providers.llm import get_llm
from app.retrieval.retriever import ScopedRetriever
from app.store import Scope, SourceStore
from app.store.files import BucketFiles, Files
from app.store.postgres import PostgresStore, make_pool
from app.usage import Price, Usage, UsageTracker, price_table

log = logging.getLogger("movinmind.answers")


# ---------------------------------------------------------------
# Chat
# ---------------------------------------------------------------
class ChatService:
    """Answer one message: all at once (answer) or piece by piece (stream)."""

    def __init__(self, graph, scope: Callable[[User | None], Scope], *,
                 preview: Callable[[str], str] | None = None,
                 prices: dict[str, Price] | None = None, log_content: bool = False):
        self.scope = scope  # who is asking → what may be searched
        self.graph = graph  # built once at startup, shared by every request
        self.preview = preview  # the output guard, on the text while it streams
        self.prices, self.log_content = prices, log_content

    def initial_state(self, request: ChatRequest, user: User | None = None) -> dict:
        roles = {"user": HumanMessage, "assistant": AIMessage}
        state = {"question": request.message,
                 "history": [roles[m.role](m.content) for m in request.history]}
        state["scope"] = self.scope(user)
        return state

    @staticmethod
    def to_response(result: dict, usage: Usage | None = None) -> ChatResponse:
        """The graph's final state → the public ChatResponse (only what clients need)."""
        sources = []
        for number, doc in enumerate(result.get("documents") or [], start=1):
            meta, page = doc.metadata, doc.metadata.get("page")
            score = meta.get("rerank_score")
            sources.append(SourceOut(
                number=number, source=str(meta.get("source", "unknown")),
                label=source_label(meta), section=meta.get("section"),
                page=page + 1 if isinstance(page, int) else None, text=doc.page_content,
                relevance=float(score) if score is not None else None,
                content_type=meta.get("content_type", "text"),
                suspicious=meta.get("suspicious")))
        return ChatResponse(
            answer=result.get("answer", ""),
            route=result.get("route", "documents"),
            answerable=result.get("answerable", True),
            citations=[CitationOut(**c) for c in result.get("citations") or []],
            sources=sources,
            queries=result.get("queries") or [],
            actions=result.get("actions") or [],
            warnings=result.get("warnings") or [],
            blocked=(result.get("guard") or {}).get("blocked"),
            model=result.get("model"),
            usage=usage_out(usage) if usage is not None else None,
        )

    def finished(self, request: ChatRequest, result: dict, tracker: UsageTracker,
                 request_id: str) -> ChatResponse:
        """The response, with its cost and id, and one log line: never the question's text
        unless LOG_CONTENT=true."""
        usage = tracker.summary(self.prices)
        response = self.to_response(result, usage)
        response.request_id = request_id
        fields = {"route": response.route, "model": response.model or "-",
                  "answerable": response.answerable, "sources": len(response.sources),
                  "ms": round(usage.latency_ms), "input_tokens": usage.input_tokens,
                  "output_tokens": usage.output_tokens, "cost_usd": round(usage.cost_usd, 6),
                  "question": logs.content(request.message, self.log_content)}
        if response.blocked:
            fields["blocked"] = response.blocked
        if response.warnings:
            fields["warnings"] = len(response.warnings)
        log.info("answer", extra=fields)
        return response

    def answer(self, request: ChatRequest, user: User | None = None) -> ChatResponse:
        state, tracker = self.initial_state(request, user), UsageTracker()
        logs.user_id.set(user.id if user else "-")
        result = self.graph.invoke(state, config={"callbacks": [tracker]})
        return self.finished(request, result, tracker, new_request_id())

    def stream(self, request: ChatRequest,
               user: User | None = None) -> Iterator[tuple[str, dict]]:
        """(event name, data) pairs: step… token… done. routes/chat.py sends them as SSE."""
        # Not a generator itself: a request that isn't allowed raises HERE, while the route
        # can still answer with a 4xx status. Inside the stream it is only an error event.
        return self._events(request, self.initial_state(request, user), user)

    def _events(self, request: ChatRequest, state: dict,
                user: User | None) -> Iterator[tuple[str, dict]]:
        shown, tracker, request_id = "", UsageTracker(), new_request_id()
        logs.user_id.set(user.id if user else "-")
        for event in stream_graph(self.graph, state, self.preview, {"callbacks": [tracker]}):
            if event.kind == "step":
                step = {"node": event.node}
                if event.node == "route":  # which way it went
                    step["route"] = event.data.get("route")
                if event.data.get("actions"):
                    step["actions"] = event.data["actions"]
                yield "step", step
            elif event.kind == "text" and event.data.startswith(shown):
                yield "token", {"text": event.data[len(shown):]}  # only the new characters
                shown = event.data
            elif event.kind == "done":
                yield "done", self.finished(request, event.data, tracker,
                                            request_id).model_dump()


def usage_out(usage: Usage) -> UsageOut:
    return UsageOut(latency_ms=round(usage.latency_ms, 1), model_calls=usage.calls,
                    input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
                    cached_tokens=usage.cached_tokens, cost_usd=round(usage.cost_usd, 6),
                    models={m: round(c, 6) for m, c in usage.models.items()},
                    steps=[StepOut(node=s.node, ms=round(s.ms, 1)) for s in usage.steps])


# ---------------------------------------------------------------
# Indexing
# ---------------------------------------------------------------
class IngestService:
    def __init__(self, indexer: Indexer, scope: Callable[[User | None], Scope]):
        self.indexer, self.scope = indexer, scope

    def index(self, source_id: UUID, user: User | None = None) -> IngestResult:
        if user is not None:
            require_admin(user)
        try:
            result = self.indexer.index(self.scope(user).workspace_id, source_id)
        except SourceNotFound:
            raise ApiError(404, "source_not_found", f"No source {source_id}.") from None
        return IngestResult(**asdict(result))


# ---------------------------------------------------------------
# Wiring: providers → services, once, at startup
# ---------------------------------------------------------------
@dataclass
class Services:
    settings: Settings
    chat: ChatService
    ingest: IngestService
    store: SourceStore
    users: UserStore | None = None  # AUTH=on only


def make_scope(settings: Settings) -> Callable[[User | None], Scope]:
    """Who is asking → what may be searched. AUTH=off: the development workspace."""
    def scope(user: User | None) -> Scope:
        if user is not None:
            return scope_of(user)
        try:
            return Scope(UUID(settings.dev_workspace_id))
        except ValueError:
            raise ApiError(500, "no_workspace", "AUTH=off needs DEV_WORKSPACE_ID.") from None

    return scope


def missing_settings(settings: Settings) -> list[str]:
    """What this server can't work without. All of it is named at once."""
    needed = {"GEMINI_API_KEY": settings.gemini_api_key, "DATABASE_URL": settings.database_url,
              "AWS_ENDPOINT_URL_S3": settings.aws_endpoint_url_s3,
              "AWS_ACCESS_KEY_ID": settings.aws_access_key_id,
              "AWS_SECRET_ACCESS_KEY": settings.aws_secret_access_key.get_secret_value()}
    return [name for name, value in needed.items() if not value]


def build_services(settings: Settings) -> Services:
    """The real ones. Fails at startup with a clear message, not at the first question."""
    if missing := missing_settings(settings):
        raise RuntimeError(f"not set: {', '.join(missing)}. See .env.example.")
    pool = make_pool(settings.database_url.get_secret_value())
    store = PostgresStore(pool, model=model_version(settings), version=index_version(settings))
    return assemble(settings, get_llm(settings), get_embeddings(settings), store,
                    BucketFiles.from_settings(settings))


def assemble(settings: Settings, llm: BaseChatModel, embeddings: Embeddings,
             store: SourceStore, files: Files, users: UserStore | None = None) -> Services:
    """The services around these providers. The tests pass fakes."""
    if users is None and settings.auth == "on":
        users = UserStore.from_settings(settings)
    scope = make_scope(settings)
    retriever = ScopedRetriever(store=store, embeddings=embeddings, k=settings.fetch_k)
    preview = OutputGuard.from_settings(settings).preview if settings.output_guard else None
    return Services(
        settings=settings,
        chat=ChatService(graph_from_settings(retriever, llm, settings), scope, preview=preview,
                         prices=price_table(settings.model_prices),
                         log_content=settings.log_content),
        ingest=IngestService(Indexer(store, files, embeddings, settings, llm), scope),
        store=store,
        users=users,
    )


def user_out(user: User | None, settings: Settings) -> UserOut:
    """GET /me. AUTH=off: one local user who may do everything."""
    if user is None:
        return UserOut(id="local", tenant=settings.dev_workspace_id, name="local", role="admin",
                       groups=["everyone"])
    return UserOut(id=user.id, tenant=user.tenant, name=user.name, role=user.role,
                   groups=user.can_read())
