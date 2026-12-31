"""
Services: what the API does, with no HTTP in sight.

    routes  ──►  services  ──►  providers
    (HTTP)       (the work)     (Gemini, the database, the bucket)

A route is handed its service (deps.py), and a service is handed its providers
(assemble). So the tests run the whole API on a fake model and an in-memory store.

Every method that reads or changes data takes the caller's Scope, which comes from the pass
(app/auth/passes.py) and from nowhere else.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Sequence
from contextlib import aclosing
from dataclasses import asdict, dataclass
from uuid import UUID

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from app.api.errors import ApiError
from app.api.schemas import (
    AnswerDone,
    AnswerRequest,
    CitationOut,
    IngestResult,
    PassageOut,
    StepOut,
    SuggestDone,
    SuggestRequest,
    UsageOut,
)
from app.auth import Pass, PassReader
from app.auth.passes import public_keys
from app.config import Settings
from app.generation.generator import suggest_questions
from app.generation.prompts import Persona, Turn
from app.graph.builder import build_draft_graph, build_graph
from app.guardrails.redaction import redact
from app.ingestion.indexer import Indexer, SourceNotFound
from app.ingestion.pipeline import index_version, model_version
from app.observability import logs
from app.providers.embeddings import get_embeddings
from app.providers.llm import get_chat_llm
from app.retrieval.retriever import ScopedRetriever
from app.store import Scope, SourceStore
from app.store.files import BucketFiles, Files
from app.store.postgres import PostgresStore, make_pool
from app.usage import Price, Usage, UsageTracker, price_table

HISTORY_LIMIT = 10  # only the last messages go into the prompts (keeps them small)

log = logging.getLogger("movinmind.answers")


# ---------------------------------------------------------------
# Answers
# ---------------------------------------------------------------
class AnswerService:
    """Answer one message, piece by piece: (event name, data) pairs (routes/answer.py)."""

    def __init__(self, graph, draft_graph=None, *, prices: dict[str, Price] | None = None,
                 redact_kinds: Sequence[str] = (), log_content: bool = False):
        # built once at startup, shared by every request
        self.graph, self.draft_graph = graph, draft_graph
        self.prices, self.redact_kinds = prices, redact_kinds
        self.log_content = log_content
        self.running: set[asyncio.Task] = set()

    @staticmethod
    def initial_state(request: AnswerRequest, scope: Scope) -> dict:
        return {"message": request.message, "scope": scope,
                "history": [Turn(m.sender, m.text) for m in request.history[-HISTORY_LIMIT:]],
                "persona": Persona(request.agent_name, request.business_name),
                "can_answer": request.can_answer, "markers": request.citations}

    async def draft(self, request: SuggestRequest,
                    caller: Pass) -> AsyncIterator[tuple[str, dict]]:
        """A reply for a team member to edit (routes/suggest.py)."""
        logs.request_id.set(caller.request_id)
        logs.workspace.set(str(caller.scope.workspace_id))
        tracker, state, first_text, ended = UsageTracker(), {}, None, "stopped"
        asked = AnswerRequest(**request.model_dump())
        try:
            async with aclosing(self._run(self.initial_state(asked, caller.scope), tracker,
                                          self.draft_graph)) as run:
                async for mode, data in run:
                    if mode == "values":
                        state = data
                    elif data["event"] == "text":
                        first_text = first_text or (time.perf_counter() - tracker.started) * 1000
                        yield "text", {"text": data["text"]}
            if not state.get("text"):
                raise RuntimeError("the model wrote no draft")
            ended = "draft"
            yield "done", SuggestDone(
                text=state["text"], model=model_used(tracker), request_id=caller.request_id,
                passages=[passage_out(n, d) for n, d in enumerate(state["documents"], start=1)],
                usage=usage_out(tracker.summary(self.prices), first_text)).model_dump()
        except Exception:
            ended = "failed"
            raise
        finally:
            self.log(asked, ended, state, tracker, first_text)

    async def stream(self, request: AnswerRequest,
                     caller: Pass) -> AsyncIterator[tuple[str, dict]]:
        logs.request_id.set(caller.request_id)
        logs.workspace.set(str(caller.scope.workspace_id))
        tracker, state, first_text, ended = UsageTracker(), {}, None, "stopped"
        try:
            async with aclosing(self._run(self.initial_state(request, caller.scope),
                                          tracker)) as run:
                async for mode, data in run:
                    if mode == "values":
                        state = data  # the last one is the final state
                        continue
                    event = data["event"]
                    if event == "text" and first_text is None:
                        first_text = (time.perf_counter() - tracker.started) * 1000
                    yield event, {k: v for k, v in data.items() if k != "event"}
            done = self.done(state, tracker, first_text, caller.request_id)
            ended = done.outcome
            yield "done", done.model_dump()
        except Exception:
            ended = "failed"
            raise
        finally:  # also when the website hangs up: "stopped"
            self.log(request, ended, state, tracker, first_text)

    async def _run(self, state: dict, tracker: UsageTracker,
                   graph=None) -> AsyncIterator[tuple[str, dict]]:
        """The graph's events. When whoever reads them leaves, the graph stops.

        The graph runs in a task of its own. A web server cancels a request again and again until
        it is over, which cuts LangGraph's own cleanup short: the model call then went on, and
        was paid for. This task is cancelled once, and cleans up in peace."""
        events: asyncio.Queue[tuple[str, dict] | None] = asyncio.Queue()

        async def work() -> None:
            try:
                async for event in (graph or self.graph).astream(
                        state, {"callbacks": [tracker]}, stream_mode=["custom", "values"]):
                    events.put_nowait(event)
            finally:
                events.put_nowait(None)

        task = asyncio.create_task(work())
        self.running.add(task)  # the loop itself only keeps a weak reference
        task.add_done_callback(self.running.discard)
        try:
            while (event := await events.get()) is not None:
                yield event
            await task  # raises what the graph raised
        finally:
            task.cancel()

    def done(self, state: dict, tracker: UsageTracker, first_text: float | None,
             request_id: str) -> AnswerDone:
        """The graph's final state → what the website needs, and nothing else."""
        return AnswerDone(
            outcome=state["outcome"], reason=state.get("reason"),
            detail=state.get("detail", ""), kind=state["kind"], text=state.get("text", ""),
            citations=[CitationOut(**{**c, "quote": redact(c["quote"], self.redact_kinds)[0]})
                       for c in state.get("citations") or []],
            passages=[passage_out(n, doc)
                      for n, doc in enumerate(state.get("documents") or [], start=1)],
            searches=state.get("searches") or [], actions=state.get("actions") or [],
            model=model_used(tracker),
            usage=usage_out(tracker.summary(self.prices), first_text), request_id=request_id)

    def log(self, request: AnswerRequest, ended: str, state: dict, tracker: UsageTracker,
            first_text: float | None) -> None:
        """One line per message: never its text, unless LOG_CONTENT=true."""
        usage = tracker.summary(self.prices)
        log.info("answer", extra={
            "outcome": ended, "reason": state.get("reason") or "-",
            "kind": state.get("kind") or "-", "passages": len(state.get("documents") or []),
            "ms": round(usage.latency_ms),
            "first_text_ms": round(first_text) if first_text else None,
            "steps": {s.node: round(s.ms) for s in usage.steps}, "model_calls": usage.calls,
            "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
            "cost_usd": round(usage.cost_usd, 6),
            "question": logs.content(request.message, self.log_content)})


def model_used(tracker: UsageTracker) -> str | None:
    """The model of the last call: the backup, if it had to step in."""
    return tracker.calls[-1].model if tracker.calls else None


def passage_out(number: int, doc: Document) -> PassageOut:
    meta, page, score = doc.metadata, doc.metadata.get("page"), doc.metadata.get("relevance")
    return PassageOut(
        number=number, chunk_id=doc.id, source_id=meta.get("source_id"),
        source=str(meta.get("source", "unknown")), section=meta.get("section"),
        page=page + 1 if isinstance(page, int) else None,
        content_type=meta.get("content_type") or "text",
        relevance=score / 10 if score is not None else None)


def usage_out(usage: Usage, first_text: float | None) -> UsageOut:
    return UsageOut(latency_ms=round(usage.latency_ms, 1),
                    first_text_ms=round(first_text, 1) if first_text is not None else None,
                    model_calls=usage.calls, input_tokens=usage.input_tokens,
                    output_tokens=usage.output_tokens, cost_usd=round(usage.cost_usd, 6),
                    steps=[StepOut(node=s.node, ms=round(s.ms, 1)) for s in usage.steps])


# ---------------------------------------------------------------
# Indexing
# ---------------------------------------------------------------
class IngestService:
    def __init__(self, indexer: Indexer):
        self.indexer = indexer

    def index(self, source_id: UUID, scope: Scope, will_retry: bool = False) -> IngestResult:
        logs.workspace.set(str(scope.workspace_id))
        try:
            result = self.indexer.index(scope.workspace_id, source_id, will_retry)
        except SourceNotFound:
            raise ApiError(404, "source_not_found", f"No source {source_id}.") from None
        return IngestResult(**asdict(result))


SAMPLE = 40  # passages the suggested questions are written from


class QuestionService:
    """The questions a visitor can tap before typing."""

    def __init__(self, store: SourceStore, llm: BaseChatModel):
        self.store, self.llm = store, llm

    async def suggest(self, scope: Scope) -> list[str]:
        logs.workspace.set(str(scope.workspace_id))
        passages = await asyncio.to_thread(self.store.sample, scope, SAMPLE)
        return await suggest_questions(self.llm, passages) if passages else []


# ---------------------------------------------------------------
# Wiring: providers → services, once, at startup
# ---------------------------------------------------------------
@dataclass
class Services:
    settings: Settings
    answers: AnswerService
    ingest: IngestService
    questions: QuestionService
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
    return assemble(settings, get_chat_llm(settings), get_embeddings(settings), store,
                    BucketFiles.from_settings(settings), PassReader(keys))


def assemble(settings: Settings, llm: BaseChatModel, embeddings: Embeddings,
             store: SourceStore, files: Files, passes: PassReader) -> Services:
    """The services around these providers. The tests pass fakes."""
    retriever = ScopedRetriever(store=store, embeddings=embeddings, k=settings.fetch_k)
    return Services(
        settings=settings,
        answers=AnswerService(build_graph(retriever, llm, settings),
                              build_draft_graph(retriever, llm, settings),
                              prices=price_table(settings.model_prices),
                              redact_kinds=settings.redact, log_content=settings.log_content),
        ingest=IngestService(Indexer(store, files, embeddings, settings, llm)),
        questions=QuestionService(store, llm),
        store=store,
        passes=passes,
    )
