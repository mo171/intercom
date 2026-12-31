"""
Services: what the API does, with no HTTP in sight.

    routes  ──►  services  ──►  providers
    (HTTP)       (the work)     (Gemini, the database, the bucket)

A route is handed its service (deps.py), and a service is handed its providers
(assemble). So the tests run the whole API on a fake model and an in-memory store.

Every method that reads or changes data takes the caller's Scope, which comes from the pass
(app/auth/passes.py) and from nowhere else.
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
)
from app.auth import PassReader
from app.auth.passes import public_keys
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

    def __init__(self, graph, *, preview: Callable[[str], str] | None = None,
                 prices: dict[str, Price] | None = None, log_content: bool = False):
        self.graph = graph  # built once at startup, shared by every request
        self.preview = preview  # the output guard, on the text while it streams
        self.prices, self.log_content = prices, log_content

    @staticmethod
    def initial_state(request: ChatRequest, scope: Scope) -> dict:
        roles = {"user": HumanMessage, "assistant": AIMessage}
        return {"question": request.message, "scope": scope,
                "history": [roles[m.role](m.content) for m in request.history]}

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

    def answer(self, request: ChatRequest, scope: Scope) -> ChatResponse:
        state, tracker = self.initial_state(request, scope), UsageTracker()
        logs.workspace.set(str(scope.workspace_id))
        result = self.graph.invoke(state, config={"callbacks": [tracker]})
        return self.finished(request, result, tracker, new_request_id())

    def stream(self, request: ChatRequest, scope: Scope) -> Iterator[tuple[str, dict]]:
        """(event name, data) pairs: step… token… done. routes/chat.py sends them as SSE."""
        shown, tracker, request_id = "", UsageTracker(), new_request_id()
        state = self.initial_state(request, scope)
        logs.workspace.set(str(scope.workspace_id))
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
    def __init__(self, indexer: Indexer):
        self.indexer = indexer

    def index(self, source_id: UUID, scope: Scope) -> IngestResult:
        logs.workspace.set(str(scope.workspace_id))
        try:
            result = self.indexer.index(scope.workspace_id, source_id)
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
    passes: PassReader


def missing_settings(settings: Settings) -> list[str]:
    """What this server can't work without. All of it is named at once."""
    needed = {"GEMINI_API_KEY": settings.gemini_api_key, "DATABASE_URL": settings.database_url,
              "RAG_PUBLIC_KEYS": settings.rag_public_keys,
              "AWS_ENDPOINT_URL_S3": settings.aws_endpoint_url_s3,
              "AWS_ACCESS_KEY_ID": settings.aws_access_key_id,
              "AWS_SECRET_ACCESS_KEY": settings.aws_secret_access_key.get_secret_value()}
    return [name for name, value in needed.items() if not value]


def build_services(settings: Settings) -> Services:
    """The real ones. Fails at startup with a clear message, not at the first question."""
    if missing := missing_settings(settings):
        raise RuntimeError(f"not set: {', '.join(missing)}. See .env.example.")
    keys = public_keys(settings.rag_public_keys)
    pool = make_pool(settings.database_url.get_secret_value())
    store = PostgresStore(pool, model=model_version(settings), version=index_version(settings))
    return assemble(settings, get_llm(settings), get_embeddings(settings), store,
                    BucketFiles.from_settings(settings), PassReader(keys))


def assemble(settings: Settings, llm: BaseChatModel, embeddings: Embeddings,
             store: SourceStore, files: Files, passes: PassReader) -> Services:
    """The services around these providers. The tests pass fakes."""
    retriever = ScopedRetriever(store=store, embeddings=embeddings, k=settings.fetch_k)
    preview = OutputGuard.from_settings(settings).preview if settings.output_guard else None
    return Services(
        settings=settings,
        chat=ChatService(graph_from_settings(retriever, llm, settings), preview=preview,
                         prices=price_table(settings.model_prices),
                         log_content=settings.log_content),
        ingest=IngestService(Indexer(store, files, embeddings, settings, llm)),
        store=store,
        passes=passes,
    )
