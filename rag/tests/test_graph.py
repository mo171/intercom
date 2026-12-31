"""The graph: which way a question goes, and what happens when nothing relevant is found.

The LLMs are scripted: each test lists the replies, in the order the graph asks for them.
"""


import pytest
from langchain_core.documents import Document

from app.generation.generator import (
    NO_ANSWER,
    classify_question,
    grade_documents,
    parse_grades,
)
from app.graph.builder import build_graph
from app.graph.nodes import make_grade_node
from tests.fakes import FixedRetriever, ScriptedLLM, passages
from tests.fakes import answer_json as as_json
from tests.fakes import grades_json as grades

LEAVE = "Every full-time employee receives 24 days of paid leave per calendar year."
DRESS = "Smart casual is fine in every office."


def retriever(*texts: str) -> FixedRetriever:
    return FixedRetriever(documents=passages(*texts))


# ---------------------------------------------------------------
# Corrective RAG: grade → retry, then give up
# ---------------------------------------------------------------
def corrective(llm, docs: FixedRetriever, max_retries: int = 1):
    return build_graph(llm, docs, grade=True, max_retries=max_retries)


def test_relevant_passages_go_straight_to_the_answer():
    llm = ScriptedLLM(replies=[
        "documents", grades(1), as_json("You get 24 days [1].", (1, "24 days of paid leave"))])
    result = corrective(llm, retriever(LEAVE, DRESS)).invoke({"question": "How much PTO?"})
    assert result["answer"] == "You get 24 days [1]."
    assert [d.page_content for d in result["documents"]] == [LEAVE]  # only the relevant one
    assert result["grade"] == {"relevant": 1, "total": 2, "reason": "checked"}
    assert result["attempts"] == 1
    assert result["actions"] == ["route → documents", 'search documents: "How much PTO?" → 2 '
                                 "candidates", "grade → 1 of 2 passages relevant: checked"]


def test_nothing_relevant_searches_again_with_a_new_query():
    docs = retriever(LEAVE)
    llm = ScriptedLLM(replies=[
        "documents", grades(), "annual paid leave days", grades(1),
        as_json("You get 24 days [1].", (1, "24 days"))])
    result = corrective(llm, docs).invoke({"question": "How much PTO?"})
    assert docs.queries == ["How much PTO?", "annual paid leave days"]  # the retry searched
    assert result["attempts"] == 2 and result["answer"] == "You get 24 days [1]."
    assert 'retry → new query "annual paid leave days"' in result["actions"]


def test_it_says_i_dont_know_without_another_llm_call():
    llm = ScriptedLLM(replies=["documents", grades(), "another query", grades()])
    result = corrective(llm, retriever(DRESS)).invoke({"question": "Berlin weather?"})
    assert result["answer"] == NO_ANSWER and result["answerable"] is False
    assert llm.unused == 0  # all 4 replies used: exactly one retry


def test_weak_passages_are_graded_without_an_llm_call():
    weak = [Document(DRESS, metadata={"source": "a.md", "rerank_score": 1.0})]
    node = make_grade_node(llm=None, min_relevance=3.0)  # no LLM: calling one would crash
    update = node({"question": "q", "documents": weak})
    assert update["documents"] == [] and update["grade"]["total"] == 1


@pytest.mark.parametrize(("reply", "relevant"), [
    (grades(2, 3), [2, 3]),
    ("Passages 1 and 3 help.", [1, 3]),
    (grades(1, 9), [1]),  # a passage that doesn't exist is dropped
    ("None of them.", []),
])
def test_grades_are_read_leniently(reply, relevant):
    docs = [Document(t) for t in ("a", "b", "c")]
    assert grade_documents(ScriptedLLM(replies=[reply]), "q", docs).relevant == relevant


def test_parse_grades_reads_json_in_a_fence():
    assert parse_grades('```json\n{"reason": "r", "relevant": [2]}\n```').relevant == [2]


# ---------------------------------------------------------------
# The agent: the LLM decides (ReAct)
# ---------------------------------------------------------------
# ---------------------------------------------------------------
# The API
# ---------------------------------------------------------------


def test_max_retries_zero_gives_up_at_once():
    docs = retriever(DRESS)
    llm = ScriptedLLM(replies=["documents", grades(reason="off topic")])
    result = corrective(llm, docs, max_retries=0).invoke({"question": "How much leave?"})
    assert result["answer"] == NO_ANSWER and result["attempts"] == 1


@pytest.mark.parametrize("reply", ["documents", "web", "database", "I am not sure", ""])
def test_anything_but_small_talk_is_looked_up(reply):
    assert classify_question(ScriptedLLM(replies=[reply]), "Write me a poem") == "documents"


def test_general_knowledge_is_not_answered():
    """The documents don't have it: no web, and no answer from the model's own knowledge."""
    llm = ScriptedLLM(replies=["documents", grades(), "capital of France", grades()])
    result = corrective(llm, retriever(DRESS)).invoke({"question": "Capital of France?"})
    assert result["answer"] == NO_ANSWER and not result["answerable"]


def test_the_graph_has_these_steps_and_no_others():
    graph = corrective(ScriptedLLM(replies=[]), retriever(LEAVE)).get_graph()
    assert set(graph.nodes) == {"__start__", "route", "chat", "transform", "retrieve", "rerank",
                                "grade", "retry", "generate", "__end__"}
