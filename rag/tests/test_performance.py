"""What an answer costs: the prices, the tracker, and batched model calls at ingestion."""


import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage

from app.config import Settings
from app.graph.builder import build_graph
from app.ingestion.contextual import add_llm_context
from app.usage import Price, UsageTracker, price_of, price_table
from tests.fakes import (
    FixedRetriever,
    RuleLLM,
    ScriptedLLM,
    answer_json,
    passages,
)

LEAVE = "Every full-time employee receives 24 days of paid leave per calendar year."


def billed(text: str, inp: int, out: int, cached: int = 0,
           model: str = "gemini-3.1-flash-lite-001") -> AIMessage:
    """A reply carrying what the provider returns with it: usage_metadata and the model name."""
    return AIMessage(text, usage_metadata={
        "input_tokens": inp, "output_tokens": out, "total_tokens": inp + out,
        "input_token_details": {"cache_read": cached}},
        response_metadata={"model_name": model})


def leave_graph(llm, **kwargs):
    return build_graph(llm, FixedRetriever(documents=passages(LEAVE)), **kwargs)


ANSWER = answer_json("You get 24 days [1].", (1, "24 days of paid leave"))


# ---------------------------------------------------------------
# Prices
# ---------------------------------------------------------------
def test_a_dated_model_name_gets_its_family_price_not_a_shorter_one():
    table = price_table({"gemini-3.1-flash": [9, 9, 9]})  # a shorter name that also matches
    assert price_of("gemini-3.1-flash-lite-001", table) == table["gemini-3.1-flash-lite"]
    assert price_of("some-local-model") is None


def test_cached_input_tokens_cost_less():
    price = Price(input=1.0, cached=0.5, output=4.0)  # per 1M tokens
    assert price.cost(1_000_000, 0) == pytest.approx(1.0)
    assert price.cost(1_000_000, 0, cached_tokens=1_000_000) == pytest.approx(0.5)
    assert price.cost(0, 1_000_000) == pytest.approx(4.0)


def test_prices_can_be_overridden_from_the_settings():
    table = price_table({"gemini-3.1-flash-lite": [1, 1, 1], "my-model": [2, 1, 3]})
    assert table["gemini-3.1-flash-lite"] == Price(1, 1, 1) and table["my-model"] == Price(2, 1, 3)
    with pytest.raises(ValueError, match="MODEL_PRICES"):
        Settings(_env_file=None, model_prices={"x": [1, 2]})


# ---------------------------------------------------------------
# The tracker: where the time and the money went
# ---------------------------------------------------------------
def test_the_tracker_charges_each_model_call_to_its_node():
    llm = ScriptedLLM(replies=[billed("documents", 300, 2), billed(ANSWER, 1500, 60, cached=1024)])
    tracker = UsageTracker()
    leave_graph(llm).invoke({"question": "How much leave?"}, config={"callbacks": [tracker]})
    usage = tracker.summary()

    assert [(c.node, c.input_tokens, c.output_tokens) for c in tracker.calls] == [
        ("route", 300, 2), ("generate", 1500, 60)]
    assert list(usage.node_ms()) == ["route", "transform", "retrieve", "rerank", "generate"]
    assert usage.calls == 2 and usage.cached_tokens == 1024
    mini = Price(0.25, 0.025, 1.50)
    expected = mini.cost(300, 2) + mini.cost(1500, 60, 1024)
    assert usage.cost_usd == pytest.approx(expected)
    assert usage.models == {"gemini-3.1-flash-lite-001": pytest.approx(expected)}
    assert "2 model calls" in usage.line() and "1,862 tokens" in usage.line()


def test_a_model_with_no_price_is_reported_not_guessed():
    llm = ScriptedLLM(replies=[billed("chat", 10, 1, model="llama-3"), billed("Hi!", 10, 3,
                                                                              model="llama-3")])
    tracker = UsageTracker()
    leave_graph(llm).invoke({"question": "hi"}, config={"callbacks": [tracker]})
    usage = tracker.summary()
    assert usage.cost_usd == 0 and usage.unpriced == ["llama-3"]
    assert "unpriced" in usage.line()


# ---------------------------------------------------------------
# Batching
# ---------------------------------------------------------------
def test_contextual_chunks_are_written_in_one_batch():
    llm = RuleLLM(rules=[("Leave", "About leave."), ("Parking", "About parking.")])
    docs = [Document("# Leave\n" + LEAVE, metadata={"source": "h.md"})]
    chunks = [Document("Leave: 24 days", metadata={"source": "h.md"}),
              Document("Parking: level 2", metadata={"source": "h.md"})]
    out = add_llm_context(chunks, docs, llm, max_concurrency=2)
    assert [c.metadata["context"].strip() for c in out] == ["About leave.", "About leave."]
    assert llm.calls == 2


# ---------------------------------------------------------------
# The API: usage in every answer, GET /usage, the daily budget
# ---------------------------------------------------------------
