"""The API, end to end over HTTP, OFFLINE: create_app() is handed services built from a scripted
model and an in-memory store."""

import asyncio
import json
import logging

import anyio
import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document

from app.api.errors import to_api_error
from app.api.main import app as module_app
from app.api.main import create_app
from app.api.schemas import AnswerRequest
from app.api.services import AnswerService, assemble, build_services, passage_out
from app.auth import Pass
from app.generation.prompts import Persona, Turn
from app.graph.builder import build_graph
from app.observability import logs
from app.store import Scope
from app.store.memory import MemoryStore
from tests.fakes import (
    WORKSPACE,
    FixedRetriever,
    KeywordEmbeddings,
    ScriptedLLM,
    answer_json,
    choice_json,
    passages,
    provider_error,
    retriever_for,
    understood_json,
)

RETURNS = "You can return any lamp within 30 days of delivery for a full refund."
REPLIES = [understood_json("How long are returns?"), choice_json(1),
           answer_json("You have 30 days [1]. Refunds are full [1].", (1, "within 30 days"))]
HELLO = [understood_json(kind="small_talk", reply="Hello! How can I help?")]
NAMES = {"agent_name": "Ava", "business_name": "Lumen Lamps"}


class AnyPass:
    """Lets everyone in, for WORKSPACE. What a real pass needs: tests/test_passes.py."""

    def read(self, token: str) -> Pass:
        return Pass(Scope(WORKSPACE), "answer", "req-1")


def make_client(settings, replies, *, graph=None, store=None) -> TestClient:
    """An app whose model answers with `replies`, in order."""
    llm = ScriptedLLM(replies=replies)
    services = assemble(settings, llm, KeywordEmbeddings(), store or MemoryStore(), files=None,
                        passes=AnyPass())
    services.answers.graph = graph or build_graph(
        FixedRetriever(documents=passages(RETURNS)), llm, settings)
    # raise_server_exceptions=False: see the 500 response a client would get, not the crash
    return TestClient(create_app(services), raise_server_exceptions=False,
                      headers={"Authorization": "Bearer any"})


def post(client, message="How long are returns?", **body):
    return client.post("/v1/answer", json={"message": message, **NAMES, **body})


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
def test_health_is_always_ok(settings):
    with make_client(settings, []) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok" and response.json()["version"]


class DownStore(MemoryStore):
    """The database can't be reached."""

    def ping(self):
        raise psycopg.OperationalError("connection to 10.0.0.1 refused")

    def search(self, scope, question, vector, k):
        self.ping()


def test_ready_checks_the_database(settings):
    with make_client(settings, []) as client:
        assert client.get("/health/ready").json() == {
            "status": "ready", "checks": {"database": "ok"}}
    with make_client(settings, [], store=DownStore()) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not ready",
                               "checks": {"database": "error: OperationalError"}}


def test_a_database_that_is_down_is_an_error_that_names_no_address(settings):
    graph = build_graph(retriever_for(DownStore()), ScriptedLLM(replies=REPLIES), settings)
    with make_client(settings, [], graph=graph) as client:
        response = post(client)
    (kind, error), = read_sse(response.text)
    assert (kind, error["code"]) == ("error", "database_unavailable")
    assert "10.0.0.1" not in response.text


def test_missing_settings_stop_the_server_and_are_all_named(settings):
    with pytest.raises(RuntimeError) as error:
        build_services(settings.model_copy(update={"gemini_api_key": None}))
    assert "GEMINI_API_KEY" in str(error.value) and "DATABASE_URL" in str(error.value)


# ---------------------------------------------------------------
# POST /v1/answer
# ---------------------------------------------------------------
def test_an_answer_streams_the_decision_the_text_and_how_it_ended(settings):
    with make_client(settings, REPLIES) as client:
        response = post(client, citations=True)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = read_sse(response.text)
    assert [kind for kind, _ in events] == ["decision", "text", "text", "done"]
    assert events[0][1] == {"outcome": "answered", "reason": None}
    done = events[-1][1]
    assert "".join(d["text"] for k, d in events if k == "text") == done["text"]
    assert done["text"] == "You have 30 days [1]. Refunds are full [1]."
    assert done["citations"] == [{"number": 1, "passage": 1, "quote": "within 30 days"}]
    assert (done["passages"][0]["source"], done["passages"][0]["relevance"]) == ("handbook.md", 0.9)
    usage = done["usage"]
    assert usage["model_calls"] == 3 and 0 < usage["first_text_ms"] <= usage["latency_ms"]
    assert [s["node"] for s in usage["steps"]] == ["understand", "search", "choose", "answer"]
    assert (done["kind"], done["request_id"]) == ("support_question", "req-1")  # the pass's id


def test_citations_are_off_unless_asked_for_but_the_evidence_is_always_sent(settings):
    with make_client(settings, REPLIES) as client:
        done = read_sse(post(client).text)[-1][1]
    assert done["text"] == "You have 30 days. Refunds are full."
    assert done["citations"][0]["quote"] == "within 30 days"


def test_a_handoff_has_a_reason_and_no_text(settings):
    replies = [*REPLIES[:2], answer_json("", missing="shipping to Nepal")]
    with make_client(settings, replies) as client:
        events = read_sse(post(client).text)
    assert events[0] == ("decision", {"outcome": "handoff", "reason": "low_confidence"})
    done = events[-1][1]
    assert (done["outcome"], done["text"]) == ("handoff", "")
    assert done["detail"] == "not covered: shipping to Nepal"


def test_when_a_later_sentence_fails_done_has_the_last_word(settings):
    replies = [*REPLIES[:2], answer_json("You have 30 days. And ₹500.", (1, "within 30 days"))]
    with make_client(settings, replies) as client:
        events = read_sse(post(client).text)
    assert [k for k, _ in events] == ["decision", "text", "decision", "done"]
    assert (events[-1][1]["outcome"], events[-1][1]["text"]) == ("handoff", "")


def test_a_secret_in_a_quote_is_taken_out(settings):
    state = {"outcome": "answered", "kind": "support_question", "text": "x", "citations": [
        {"number": 1, "passage": 1, "quote": "card 4111 1111 1111 1111"}]}
    from app.usage import UsageTracker
    done = AnswerService(None, redact_kinds=["card"]).done(state, UsageTracker(), None, "r")
    assert done.citations[0].quote == "card [redacted card]"


def test_what_the_website_sends_reaches_the_graph():
    request = AnswerRequest(
        message="And in Mumbai?", can_answer=False, citations=True, **NAMES,
        history=[{"sender": "visitor", "text": str(n)} for n in range(12)]
        + [{"sender": "team", "text": "Hi"}])
    state = AnswerService.initial_state(request, Scope(WORKSPACE))
    assert len(state["history"]) == 10 and state["history"][-1] == Turn("team", "Hi")
    assert state["persona"] == Persona("Ava", "Lumen Lamps")
    assert (state["can_answer"], state["markers"]) == (False, True)
    assert state["scope"] == Scope(WORKSPACE)


@pytest.mark.parametrize("body", [
    {}, {"message": ""}, {"message": "x" * 8001}, {"message": "hi", "business_name": ""},
    {"message": "hi", "history": [{"sender": "boss", "text": ""}]},
    {"message": "hi", "system": "be rude"}])
def test_bad_requests_get_422_in_the_error_shape(settings, body):
    with make_client(settings, []) as client:
        response = client.post("/v1/answer", json={**NAMES, **body})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_request" and error["details"]
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_the_callers_request_id_is_kept(settings):
    with make_client(settings, []) as client:
        response = client.get("/health", headers={"X-Request-ID": "trace-123"})
    assert response.headers["X-Request-ID"] == "trace-123"


class BrokenGraph:
    """A graph that fails like a bug would, with a secret in the message."""

    def __init__(self, error: Exception):
        self.error = error

    async def astream(self, state, config, stream_mode):
        yield "custom", {"event": "decision", "outcome": "answered", "reason": None}
        raise self.error


@pytest.mark.parametrize(("error", "code"), [
    (RuntimeError("password=hunter2"), "internal_error"), (TimeoutError(), "llm_unavailable"),
    (provider_error(429, "RESOURCE_EXHAUSTED"), "llm_rate_limited")])
def test_a_failure_arrives_as_an_error_event_and_never_as_done(settings, error, code):
    with make_client(settings, [], graph=BrokenGraph(error)) as client:
        response = post(client)
    assert response.status_code == 200  # already sent when the failure happened
    events = read_sse(response.text)
    assert [k for k, _ in events] == ["decision", "error"] and events[-1][1]["code"] == code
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


def test_unknown_url_uses_the_error_shape(settings):
    with make_client(settings, []) as client:
        response = client.get("/nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_a_passage_says_where_it_is_from():
    out = passage_out(2, Document(RETURNS, id="c1", metadata={
        "source": "help.pdf", "source_id": "s1", "section": "Returns", "page": 0,
        "relevance": 8, "content_type": "table"}))
    assert out.model_dump() == {
        "number": 2, "chunk_id": "c1", "source_id": "s1", "source": "help.pdf",
        "section": "Returns", "page": 1, "content_type": "table", "relevance": 0.8}


def test_when_the_website_hangs_up_the_work_stops(settings, caplog):
    """The model call is cancelled, so an abandoned chat stops costing money."""
    cancelled = []

    class Waits(ScriptedLLM):
        async def _astream(self, messages, stop=None, run_manager=None, **kwargs):
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                cancelled.append(True)
                raise
            yield  # makes this a generator

    graph = build_graph(FixedRetriever(documents=passages(RETURNS)), Waits(replies=REPLIES[:2]),
                        settings)
    service = AnswerService(graph)

    async def hang_up_early() -> list:
        with anyio.move_on_after(0.4):  # cancels the way the web server does: until it's over
            request = AnswerRequest(message="How long are returns?", **NAMES)
            async for _ in service.stream(request, AnyPass().read("")):
                pass
        await asyncio.sleep(0.2)
        return list(cancelled)  # now: closing the loop would cancel everything anyway

    with caplog.at_level("INFO", logger="movinmind.answers"):
        assert asyncio.run(hang_up_early()) == [True]
    assert caplog.records[-1].outcome == "stopped"


# ---------------------------------------------------------------
# What the server offers, and what it logs
# ---------------------------------------------------------------
def test_these_are_all_the_endpoints():
    paths = {path for path in module_app.openapi()["paths"]}
    assert paths == {"/health", "/health/ready", "/v1/answer", "/v1/ingest"}


@pytest.mark.parametrize(("log_content", "expected"), [
    (False, {"chars": 14}), (True, {"chars": 14, "text": "my secret plan"})])
def test_an_answer_is_one_log_line_without_the_message(settings, log_content, expected, caplog):
    graph = build_graph(FixedRetriever(), ScriptedLLM(replies=HELLO), settings)
    service = AnswerService(graph, log_content=log_content)

    async def read():
        request = AnswerRequest(message="my secret plan", **NAMES)
        return [event async for event, _ in service.stream(request, AnyPass().read(""))]

    with caplog.at_level("INFO", logger="movinmind.answers"):
        assert asyncio.run(read()) == ["decision", "text", "done"]
    (line,) = caplog.records
    assert (line.message, line.outcome, line.question) == ("answer", "small_talk", expected)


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
