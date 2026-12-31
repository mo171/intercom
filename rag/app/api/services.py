"""
Services: what the API does, with no HTTP in sight.

    routes  ──►  services  ──►  providers
    (HTTP)       (the work)     (Gemini, the vector store)

A route is handed its service (deps.py), and a service is handed its providers
(build_services). So the tests run the whole API on a fake model and an in-memory store.

Every method that reads or changes data takes the USER (None = AUTH=off). What a user may
see is decided in one place: app/auth/access.py.
"""

import logging
import uuid
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.vectorstores import VectorStore

from app.api.errors import ApiError
from app.api.schemas import (
    ChatRequest,
    ChatResponse,
    CitationOut,
    DocumentInfo,
    DocumentList,
    Job,
    SourceOut,
    StepOut,
    UsageOut,
    UserOut,
)
from app.auth import User, UserStore, access_filter, require_admin, scoped
from app.config import ROOT, Settings
from app.generation.streaming import stream_graph
from app.graph.builder import graph_from_store
from app.guardrails import OutputGuard
from app.ingestion.index import DocumentIndex, delete_file
from app.ingestion.loaders import SUPPORTED
from app.ingestion.metadata import source_label
from app.ingestion.pipeline import image_folder
from app.observability import logs, new_request_id
from app.providers.embeddings import get_embeddings
from app.providers.llm import get_llm
from app.providers.vectorstore import (
    clear_vector_store,
    count_chunks,
    delete_chunks,
    get_vector_store,
    stored_metadatas,
)
from app.retrieval.filters import python_filter
from app.usage import Price, Usage, UsageTracker, price_table
from app.workers import Ingestor, MemoryJobStore

log = logging.getLogger("movinmind.answers")
MISSING_KEY = "GEMINI_API_KEY is not set: copy .env.example to .env and add your key."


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

    def initial_state(self, request: ChatRequest, user: User | None = None) -> dict:
        roles = {"user": HumanMessage, "assistant": AIMessage}
        state = {"question": request.message,
                 "history": [roles[m.role](m.content) for m in request.history]}
        # The request's filters + the user's scope (tenant, groups). AUTH=off: as they are.
        filters = scoped(request.filters.as_dict() if request.filters else None, user)
        if filters:
            state["filters"] = filters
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
                image=meta.get("image"), suspicious=meta.get("suspicious")))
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
# Documents
# ---------------------------------------------------------------
class DocumentService:
    """Accept uploads, index them after the response, and report progress."""

    def __init__(self, vector_store: VectorStore, settings: Settings,
                 llm: BaseChatModel | None = None, *, index: DocumentIndex | None = None,
                 jobs: MemoryJobStore | None = None):
        self.vector_store, self.settings = vector_store, settings
        self.upload_dir = ROOT / settings.upload_dir
        self.max_bytes = settings.max_upload_mb * 1024 * 1024
        self.index = index or DocumentIndex.from_settings(settings)
        self.jobs = jobs or MemoryJobStore()
        self.ingestor = Ingestor(vector_store, settings, self.jobs, self.index, llm)

    def check(self, filename: str | None, size: int) -> str:
        """Validate one upload; return the safe file name to store it under."""
        # Path(...).name drops any folders: "../../app/config.py" becomes "config.py",
        # so an upload can never be written outside upload_dir.
        name = Path(filename or "").name
        if not name:
            raise ApiError(400, "missing_file_name", "Every uploaded file needs a name.")
        if Path(name).suffix.lower() not in SUPPORTED:
            raise ApiError(415, "unsupported_file_type",
                           f"{name}: supported types are {', '.join(sorted(SUPPORTED))}.")
        if size == 0:
            raise ApiError(400, "empty_file", f"{name} is empty.")
        if size > self.max_bytes:
            raise ApiError(413, "file_too_large",
                           f"{name} is over the {self.settings.max_upload_mb} MB limit.")
        return name

    def tenant(self, user: User | None) -> str:
        return user.tenant if user else self.settings.default_tenant

    def check_upload(self, user: User | None, group: str) -> None:
        """Only a tenant's admins add documents, to a group they belong to."""
        require_admin(user)
        if user is not None and group not in user.can_read():
            raise ApiError(403, "forbidden", f"You are not in the group {group!r}: you "
                                             "could upload to it, but never read it back.")

    def save(self, name: str, content: bytes, user: User | None = None) -> Path:
        folder = self.upload_dir / self.tenant(user)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        path.write_bytes(content)  # same name again = replace (and re-ingest) the file
        return path

    def create_job(self, names: list[str], user: User | None = None) -> Job:
        return self.jobs.create(uuid.uuid4().hex, names, self.tenant(user))

    def enqueue(self, job: Job, paths: list[Path], group: str, user: User | None,
                background) -> None:
        """Index the files one after the other, once the response has been sent."""
        for n, path in enumerate(paths):
            background.add_task(self.ingestor.run_file, job.id, n, path, self.tenant(user),
                                group)

    def delete_document(self, source: str, user: User | None = None) -> int:
        """One file's chunks out of the knowledge base (admins only)."""
        require_admin(user)
        tenant = self.tenant(user)
        if self.index.get(tenant, source) is None and not any(
                d.source == source for d in self.list_documents(user).documents):
            raise ApiError(404, "document_not_found", f"No document named {source}.")
        return delete_file(source, self.vector_store, self.index, tenant)

    def get_job(self, job_id: str, user: User | None = None) -> Job:
        found = self.jobs.get(job_id)
        if found is None or found[1] != self.tenant(user):  # another tenant's: not found
            raise ApiError(404, "job_not_found", f"No ingestion job with id {job_id}.")
        return found[0]

    def list_documents(self, user: User | None = None) -> DocumentList:
        """The files this user can search (AUTH=off: all of them), with their group."""
        metadatas = stored_metadatas(self.vector_store)
        if user is not None:
            visible = python_filter(access_filter(user))
            metadatas = [m for m in metadatas if visible(Document(page_content="", metadata=m))]
        counts = Counter((m.get("source", "unknown"), m.get("group")) for m in metadatas)
        return DocumentList(
            documents=[DocumentInfo(source=s, chunks=n, group=g)
                       for (s, g), n in sorted(counts.items(), key=lambda kv: str(kv[0]))],
            total_chunks=sum(counts.values()))

    def count(self) -> int:
        return count_chunks(self.vector_store)

    def clear(self, user: User | None = None) -> None:
        """Delete every chunk (AUTH=on: every chunk OF THE TENANT, admins only)."""
        if user is None:
            clear_vector_store(self.vector_store)
            for record in self.index.records():
                self.index.remove(record.tenant, record.source)
        else:
            require_admin(user)
            delete_chunks(self.vector_store, {"tenant": user.tenant})
            self.index.remove(user.tenant)

    def image_path(self, name: str, user: User | None = None) -> Path:
        """A picture taken from a document at ingestion, only from the user's tenant."""
        image_dir = image_folder(self.settings, self.tenant(user)).resolve()
        path = (image_dir / Path(name).name).resolve()  # .name: never outside image_dir
        if path.suffix.lower() != ".png" or not path.is_file() or path.parent != image_dir:
            raise ApiError(404, "image_not_found", f"No image named {name}.")
        return path


# ---------------------------------------------------------------
# Wiring: providers → services, once, at startup
# ---------------------------------------------------------------
@dataclass
class Services:
    settings: Settings
    chat: ChatService
    documents: DocumentService
    users: UserStore | None = None  # AUTH=on only


def build_services(settings: Settings, llm: BaseChatModel | None = None,
                   vector_store: VectorStore | None = None,
                   users: UserStore | None = None) -> Services:
    """Create the providers (unless given: tests pass fakes), then the services."""
    if llm is None and settings.gemini_api_key is None:
        # Fail at startup with a clear message, not at the first question with a traceback
        raise RuntimeError(MISSING_KEY)
    llm = llm or get_llm(settings)
    if vector_store is None:
        vector_store = get_vector_store(settings, get_embeddings(settings))
    if users is None and settings.auth == "on":
        users = UserStore.from_settings(settings)
    preview = OutputGuard.from_settings(settings).preview if settings.output_guard else None
    return Services(
        settings=settings,
        chat=ChatService(graph_from_store(vector_store, llm, settings),
                         preview=preview,
                         prices=price_table(settings.model_prices),
                         log_content=settings.log_content),
        documents=DocumentService(vector_store, settings, llm),
        users=users,
    )


def user_out(user: User | None, settings: Settings) -> UserOut:
    """GET /me. AUTH=off: one local user who may do everything."""
    if user is None:
        return UserOut(id="local", tenant=settings.default_tenant, name="local", role="admin",
                       groups=["everyone"])
    return UserOut(id=user.id, tenant=user.tenant, name=user.name, role=user.role,
                   groups=user.can_read())
