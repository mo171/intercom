"""The model provider: what Google's client is asked for, how uploads are paced, and what
its failures mean. No network: the client here is a fake."""

import asyncio
from types import SimpleNamespace

import httpx
import pytest

from app.providers.embeddings import GeminiEmbeddings, Pacer, get_embeddings, unit
from app.providers.errors import provider_problem
from app.providers.llm import get_chat_llm, get_llm
from tests.fakes import provider_error


class Clock:
    """Time that only moves when something sleeps."""

    def __init__(self):
        self.now, self.slept = 0.0, []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(round(seconds, 2))
        self.now += seconds


class FakeClient:
    """client.models.embed_content: the vectors, or an error first."""

    def __init__(self, errors: tuple[Exception, ...] = (), size: int = 4, short: bool = False):
        self.models, self.calls = self, []
        self.errors, self.size, self.short = list(errors), size, short

    def embed_content(self, *, model, contents, config):
        self.calls.append([c.parts[0].text for c in contents])
        if self.errors:
            raise self.errors.pop(0)
        count = len(contents) - 1 if self.short else len(contents)
        assert config.output_dimensionality == self.size
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[3.0, 4.0] + [0.0] * (
            self.size - 2)) for _ in range(count)])


def make(client: FakeClient, per_minute: int = 0) -> tuple[GeminiEmbeddings, Clock]:
    clock = Clock()
    return GeminiEmbeddings(client, "m", 4, Pacer(per_minute, clock, clock.sleep)), clock


# ---- pacing ----
def test_passages_wait_for_the_next_minute_and_never_exceed_the_limit():
    clock = Clock()
    pacer, sent = Pacer(80, clock, clock.sleep), []
    for _ in range(12):  # 240 passages: three minutes' worth
        pacer.wait_for(20)
        sent += [clock.now] * 20
    assert sent[-1] == 120  # minutes 0, 1 and 2
    assert all(sum(t <= s < t + 60 for s in sent) <= 80 for t in sent)


def test_no_limit_never_waits_and_an_impossible_batch_is_an_error_not_a_hang():
    clock = Clock()
    Pacer(0, clock, clock.sleep).wait_for(10_000)
    assert clock.slept == []
    with pytest.raises(ValueError, match="only 5 a minute"):
        Pacer(5, clock, clock.sleep).wait_for(6)


def test_a_question_never_waits_behind_an_upload():
    embeddings, clock = make(FakeClient(), per_minute=20)
    embeddings.embed_documents(["passage"] * 20)  # this minute is used up
    embeddings.embed_query("Can I return this?")
    assert clock.slept == []


# ---- what is sent, what comes back ----
def test_questions_and_passages_say_what_they_are_for():
    client = FakeClient()
    embeddings, _ = make(client)
    embeddings.embed_query("refund?")
    embeddings.embed_documents(["Refunds take 14 days."])
    assert client.calls == [["task: search result | query: refund?"],
                            ["title: none | text: Refunds take 14 days."]]


def test_many_passages_go_in_batches_and_keep_their_number():
    client = FakeClient()
    embeddings, _ = make(client)
    vectors = embeddings.embed_documents([f"p{n}" for n in range(45)])
    assert [len(c) for c in client.calls] == [20, 20, 5] and len(vectors) == 45
    assert vectors[0] == pytest.approx([0.6, 0.8, 0, 0])  # length 1
    assert embeddings.embed_documents([]) == []


def test_a_missing_or_empty_vector_is_an_error_not_a_bad_index():
    embeddings, _ = make(FakeClient(short=True))
    with pytest.raises(ValueError, match="asked for 2 vectors"):
        embeddings.embed_documents(["a", "b"])
    with pytest.raises(ValueError, match="empty vector"):
        unit([0.0, 0.0])


# ---- failures ----
def test_an_upload_waits_out_a_rate_limit_and_gives_up_after_the_last_try():
    limited = provider_error(429, "RESOURCE_EXHAUSTED")
    embeddings, clock = make(FakeClient((limited,)))
    assert len(embeddings.embed_documents(["a"])) == 1 and clock.slept == [15.0]

    embeddings, clock = make(FakeClient((limited,) * 3))
    with pytest.raises(RuntimeError):
        embeddings.embed_documents(["a"])
    assert clock.slept == [15.0, 45.0]


def test_a_wrong_key_and_a_question_fail_at_once():
    embeddings, clock = make(FakeClient((provider_error(400, "API_KEY_INVALID"),)))
    with pytest.raises(RuntimeError):
        embeddings.embed_documents(["a"])
    embeddings, clock = make(FakeClient((provider_error(429, "RESOURCE_EXHAUSTED"),)))
    with pytest.raises(RuntimeError):
        embeddings.embed_query("q")  # a person is waiting: no silent minute
    assert clock.slept == []


@pytest.mark.parametrize(("error", "problem"), [
    (provider_error(429, "RESOURCE_EXHAUSTED"), "rate_limited"),
    (provider_error(400, "API_KEY_INVALID"), "auth"),
    (provider_error(403, "PERMISSION_DENIED"), "auth"),
    (provider_error(503, "UNAVAILABLE"), "unavailable"),
    (httpx.ReadTimeout("slow"), "unavailable"),
    (provider_error(400, "INVALID_ARGUMENT"), None),
    (KeyError("a bug of ours"), None),
])
def test_what_a_failure_means(error, problem):
    assert provider_problem(error) == problem


def test_no_key_is_a_clear_error(settings):
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        get_embeddings(settings.model_copy(update={"gemini_api_key": None}))


def test_a_model_over_its_limit_is_left_alone_for_a_minute(settings, monkeypatch):
    calls, clock = [], [100.0]

    async def refuse(self, *args, **kwargs):
        calls.append(1)
        raise provider_error(429, "RESOURCE_EXHAUSTED")

    monkeypatch.setattr("langchain_google_genai.ChatGoogleGenerativeAI._agenerate", refuse)
    monkeypatch.setattr("app.providers.llm.time.monotonic", lambda: clock[0])
    model = get_llm(settings)
    for passed, asked in ((0, 1), (30, 1), (31, 2)):  # at 0, 30 and 61 seconds
        clock[0] += passed
        with pytest.raises(Exception, match="Error calling model"):
            asyncio.run(model._agenerate([]))
        assert len(calls) == asked


def test_the_backup_models_come_in_order_and_the_first_gets_a_second_chance(settings):
    chosen = get_chat_llm(settings.model_copy(update={"backup_models": "b, c"}))
    assert [m.model.split("/")[-1] for m in chosen.runnables] == [settings.llm_model, "b", "c", "b"]
    assert not hasattr(get_chat_llm(settings.model_copy(update={"backup_models": ""})), "fallbacks")
