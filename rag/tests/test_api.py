"""Section 6: the FastAPI app, end to end over HTTP.

Every test runs OFFLINE: create_app() is handed services built from a fake LLM and an
in-memory vector store. That is dependency injection paying off.
"""

import json
import logging

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.language_models import FakeListChatModel
from pydantic import SecretStr

from app.api.errors import to_api_error
from app.api.main import app as module_app
from app.api.main import create_app
from app.api.schemas import ChatRequest
from app.api.services import ChatService, assemble, build_services, make_scope
from app.graph.builder import build_graph
from app.observability import logs
from app.store import Scope
from app.store.memory import MemoryStore
from tests.fakes import (
    WORKSPACE,
    FixedRetriever,
    KeywordEmbeddings,
    passages,
    provider_error,
    retriever_for,
)
from tests.fakes import answer_json as as_json

LEAVE = "Every full-time employee receives 24 days of paid leave per calendar year."
HANDBOOK = "# Leave\n\n## Annual leave\n\n" + LEAVE + "\n"


def leave_retriever() -> FixedRetriever:
    return FixedRetriever(documents=passages(LEAVE))


@pytest.fixture
def api_settings(settings):
    return settings.model_copy(update={"reranker": "none"})


def make_client(settings, replies, *, graph=None, store=None, embeddings=None) -> TestClient:
    """An app whose LLM answers with `replies`, in order, on an in-memory store."""
    llm = FakeListChatModel(responses=replies)
    services = assemble(settings, llm, embeddings or KeywordEmbeddings(),
                        store or MemoryStore(), files=None)
    services.chat.graph = graph or build_graph(llm, leave_retriever())
    # raise_server_exceptions=False: see the 500 response a client would get, not the crash
    return TestClient(create_app(services), raise_server_exceptions=False)


def read_sse(text: str) -> list[tuple[str, dict]]:
    """Parse a Server-Sent Events body into (event, data) pairs."""
    events = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.split("\n"))
        events.append((lines["event"], json.loads(lines["data"])))
    return events


# ---------------------------------------------------------------
# Health
# ---------------------------------------------------------------
def test_health_is_always_ok(api_settings):
    with make_client(api_settings, ["x"]) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok" and response.json()["version"]


class DownStore(MemoryStore):
    """The database can't be reached."""

    def ping(self):
        raise psycopg.OperationalError("connection to 10.0.0.1 refused")

    def search(self, scope, question, vector, k):
        self.ping()


def test_ready_checks_the_database(api_settings):
    with make_client(api_settings, ["x"]) as client:
        assert client.get("/health/ready").json() == {
            "status": "ready", "checks": {"database": "ok"}}
    with make_client(api_settings, ["x"], store=DownStore()) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not ready",
                               "checks": {"database": "error: OperationalError"}}


def test_a_database_that_is_down_is_a_503_that_names_no_address(api_settings):
    graph = build_graph(FakeListChatModel(responses=["documents"]), retriever_for(DownStore()))
    with make_client(api_settings, [], graph=graph) as client:
        response = client.post("/chat", json={"message": "How much leave?"})
    assert (response.status_code, response.json()["error"]["code"]) == (
        503, "database_unavailable")
    assert "10.0.0.1" not in response.text


def test_missing_settings_stop_the_server_and_are_all_named(api_settings):
    with pytest.raises(RuntimeError) as error:
        build_services(api_settings.model_copy(update={"gemini_api_key": None}))
    assert "GEMINI_API_KEY" in str(error.value) and "DATABASE_URL" in str(error.value)


# ---------------------------------------------------------------
# POST /chat
# ---------------------------------------------------------------
def test_chat_returns_the_answer_with_checked_citations_and_sources(api_settings):
    reply = as_json("You get 24 days of paid leave [1].", (1, "24 days of paid leave"))
    with make_client(api_settings, ["documents", reply]) as client:
        response = client.post("/chat", json={"message": "How much leave do I get?"})
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "You get 24 days of paid leave [1]."
    assert body["route"] == "documents" and body["answerable"] is True
    assert body["citations"] == [{"passage": 1, "source": "handbook.md — Leave",
                                  "quote": "24 days of paid leave", "verified": True}]
    assert body["sources"] == [{"number": 1, "source": "handbook.md", "section": "Leave",
                                "label": "handbook.md — Leave", "page": None,
                                "text": LEAVE, "relevance": None, "content_type": "text",
                                "suspicious": None}]


def test_small_talk_has_no_sources(api_settings):
    with make_client(api_settings, ["chat", "Hello! How can I help?"]) as client:
        response = client.post("/chat", json={"message": "hi"})
    body = response.json()
    usage = body.pop("usage")
    assert usage["model_calls"] == 2 and usage["latency_ms"] > 0
    assert body.pop("request_id") == response.headers["X-Request-ID"]
    assert body == {"answer": "Hello! How can I help?", "route": "chat", "answerable": True,
                    "citations": [], "sources": [], "queries": [], "actions": ["route → chat"],
                    "warnings": [], "blocked": None, "model": None}


def test_the_history_and_the_scope_reach_the_graph(api_settings):
    request = ChatRequest(message="And sick leave?",
                          history=[{"role": "user", "content": "PTO?"},
                                   {"role": "assistant", "content": "24 days."}])
    state = ChatService(None, make_scope(api_settings)).initial_state(request)
    assert [m.type for m in state["history"]] == ["human", "ai"]
    assert state["scope"] == Scope(WORKSPACE)


def test_without_a_workspace_nothing_is_searched(api_settings):
    nobody = api_settings.model_copy(update={"dev_workspace_id": ""})
    with make_client(nobody, ["documents", "x"]) as client:
        response = client.post("/chat", json={"message": "How much leave?"})
    assert (response.status_code, response.json()["error"]["code"]) == (500, "no_workspace")


@pytest.mark.parametrize("body", [{}, {"message": ""}, {"message": "x" * 4001},
                                  {"message": "hi", "history": [{"role": "boss", "content": ""}]}])
def test_bad_requests_get_422_in_the_error_shape(api_settings, body):
    with make_client(api_settings, ["x"]) as client:
        response = client.post("/chat", json=body)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_request" and error["details"]
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_the_callers_request_id_is_kept(api_settings):
    with make_client(api_settings, ["x"]) as client:
        response = client.get("/health", headers={"X-Request-ID": "trace-123"})
    assert response.headers["X-Request-ID"] == "trace-123"


class BrokenGraph:
    """A graph that fails like a bug would, with a secret in the message."""

    def invoke(self, state):
        raise RuntimeError("password=hunter2")

    def stream(self, state, stream_mode):
        raise RuntimeError("password=hunter2")
        yield  # makes this a generator


def test_a_bug_becomes_a_500_without_leaking_details(api_settings):
    with make_client(api_settings, ["x"], graph=BrokenGraph()) as client:
        response = client.post("/chat", json={"message": "hi"})
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "hunter2" not in response.text


def test_model_provider_errors_get_a_precise_status():
    rate_limited = provider_error(429, "RESOURCE_EXHAUSTED")
    assert (to_api_error(rate_limited).status, to_api_error(rate_limited).code) == (
        429, "llm_rate_limited")
    assert to_api_error(provider_error(503, "UNAVAILABLE")).status == 503
    assert to_api_error(httpx.ConnectError("refused")).status == 503
    assert to_api_error(provider_error(400, "API_KEY_INVALID")).code == "llm_auth_failed"
    assert to_api_error(provider_error(400, "INVALID_ARGUMENT")).code == "internal_error"
    assert to_api_error(KeyError("x")).code == "internal_error"


def test_unknown_url_uses_the_error_shape(api_settings):
    with make_client(api_settings, ["x"]) as client:
        response = client.get("/nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


# ---------------------------------------------------------------
# POST /chat/stream
# ---------------------------------------------------------------
def test_stream_sends_steps_then_tokens_then_done(api_settings):
    reply = as_json("You get 24 days of paid leave [1].", (1, "24 days of paid leave"))
    with make_client(api_settings, ["documents", reply]) as client:
        response = client.post("/chat/stream", json={"message": "How much leave?"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = read_sse(response.text)
    kinds = [kind for kind, _ in events]
    assert kinds[0] == "step" and kinds[-1] == "done" and "token" in kinds
    assert kinds.index("token") > kinds.index("step")
    steps = [data["node"] for kind, data in events if kind == "step"]
    assert steps == ["route", "transform", "retrieve", "rerank", "generate"]
    assert events[0][1] == {"node": "route", "route": "documents",  # which way it went
                            "actions": ["route → documents"]}  # Section 9
    tokens = "".join(data["text"] for kind, data in events if kind == "token")
    done = events[-1][1]
    assert tokens == done["answer"] == "You get 24 days of paid leave [1]."
    assert done["citations"][0]["verified"] is True


def test_a_failure_mid_stream_arrives_as_an_error_event(api_settings):
    with make_client(api_settings, ["x"], graph=BrokenGraph()) as client:
        response = client.post("/chat/stream", json={"message": "hi"})
    assert response.status_code == 200  # already sent when the failure happened
    (kind, data), = read_sse(response.text)
    assert kind == "error" and data["code"] == "internal_error"
    assert "hunter2" not in response.text


# ---------------------------------------------------------------
# API key
# ---------------------------------------------------------------
def test_api_key_protects_everything_but_health(api_settings):
    locked = api_settings.model_copy(update={"api_key": SecretStr("s3cret")})
    with make_client(locked, ["chat", "hi", "chat", "hi"]) as client:
        assert client.get("/health").status_code == 200
        response = client.post("/chat", json={"message": "hi"})
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "invalid_api_key"
        assert client.post("/chat", json={"message": "hi"},
                           headers={"X-API-Key": "wrong"}).status_code == 401
        assert client.post("/chat", json={"message": "hi"},
                           headers={"X-API-Key": "s3cret"}).status_code == 200
        assert client.get("/me").status_code == 401


# ---------------------------------------------------------------
# Section 7: what the UI needs from the API
# ---------------------------------------------------------------
def test_sources_carry_their_text_relevance_and_the_queries():
    doc = Document(LEAVE, metadata={"source": "handbook.md", "rerank_score": 8})
    response = ChatService.to_response({"answer": "24 days [1].", "documents": [doc],
                                        "queries": ["paid leave days", "PTO allowance"]})
    assert response.sources[0].text == LEAVE and response.sources[0].relevance == 8.0
    assert response.queries == ["paid leave days", "PTO allowance"]


# ---------------------------------------------------------------
# What the server offers, and what it logs
# ---------------------------------------------------------------
def test_these_are_all_the_endpoints():
    paths = {path for path in module_app.openapi()["paths"]}
    assert paths == {"/health", "/health/ready", "/auth/token", "/me", "/chat", "/chat/stream",
                     "/ingest"}


@pytest.mark.parametrize(("log_content", "expected"), [
    (False, {"chars": 14}), (True, {"chars": 14, "text": "my secret plan"})])
def test_an_answer_is_one_log_line_without_the_question(log_content, expected, caplog):
    graph = build_graph(FakeListChatModel(responses=["chat", "Hello!"]), leave_retriever())
    with caplog.at_level("INFO", logger="movinmind.answers"):
        service = ChatService(graph, lambda user: Scope(WORKSPACE), log_content=log_content)
        service.answer(ChatRequest(message="my secret plan"))
    (line,) = caplog.records
    assert (line.message, line.route, line.question) == ("answer", "chat", expected)


def test_json_logs_carry_the_request_id_and_extras():
    token = logs.request_id.set("req-1")
    try:
        record = logging.LogRecord("movinmind", logging.INFO, "", 0, "answer", (), None)
        record.ms = 812
        line = json.loads(logs.JsonFormatter().format(record))
    finally:
        logs.request_id.reset(token)
    assert (line["severity"], line["message"], line["request_id"], line["ms"]) == (
        "INFO", "answer", "req-1", 812)
