"""Section 4: hybrid search, reranking, query transformations, parents, contextual chunks.

Everything runs offline: fake embeddings, and a fake LLM that replies from a script.
"""

import json

from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models import FakeListChatModel
from langchain_core.messages import AIMessage, HumanMessage

from app.config import ROOT
from app.graph.builder import graph_from_settings
from app.ingestion.contextual import add_headers, add_llm_context
from app.ingestion.loaders import load_path
from app.retrieval.keywords import BM25, reciprocal_rank_fusion, tokenize
from app.retrieval.query_transform import standalone_question
from app.retrieval.reranker import (
    LLMReranker,
    get_reranker,
    parse_scores,
)
from tests.fakes import FixedRetriever, ScriptedLLM, passages

SAMPLE = ROOT / "data" / "sample"
EMBEDDINGS = DeterministicFakeEmbedding(size=32)


def doc(text: str, source: str = "a.md", **meta) -> Document:
    return Document(page_content=text, metadata={"source": source, **meta})


# ---------------------------------------------------------------
# BM25 + Reciprocal Rank Fusion
# ---------------------------------------------------------------
def test_tokenize_lowercases_and_drops_common_words():
    assert tokenize("What is the MFA policy?") == ["mfa", "policy"]


def test_bm25_ranks_the_rare_exact_term_first():
    docs = [doc("Our policy covers many things. Policy, policy."),
            doc("Multi-factor authentication (MFA) is mandatory."),
            doc("Leave policy: 24 days.")]
    found = BM25(docs).search("MFA policy", k=3)
    # "mfa" is in 1 chunk, "policy" in 2: the rarer word counts more, even said only once.
    assert "MFA" in found[0].page_content


def test_bm25_returns_nothing_without_shared_words():
    assert BM25([doc("Paid leave is 24 days.")]).search("parking garage", k=3) == []


def test_rrf_rewards_chunks_found_by_both_searches():
    a, b, c = doc("A"), doc("B"), doc("C")
    fused = reciprocal_rank_fusion([[a, b], [b, c]])
    assert [d.page_content for d in fused] == ["B", "A", "C"]
    assert fused[0].metadata["fusion_score"] == round(1 / 62 + 1 / 61, 4)


# ---------------------------------------------------------------
# Rerankers
# ---------------------------------------------------------------
def test_llm_reranker_reorders_by_score():
    docs = [doc("one"), doc("two"), doc("three")]
    llm = FakeListChatModel(responses=["1: 2\n2: 9\n3: 5"])
    best = LLMReranker(llm).rerank("question", docs, top_n=2)
    assert [d.page_content for d in best] == ["two", "three"]
    assert best[0].metadata["rerank_score"] == 9


def test_llm_reranker_keeps_the_search_order_when_the_reply_is_unreadable():
    docs = [doc("one"), doc("two"), doc("three")]
    best = LLMReranker(FakeListChatModel(responses=["I can't rate these."])).rerank("q", docs, 2)
    assert [d.page_content for d in best] == ["one", "two"]


def test_parse_scores_accepts_common_formats():
    assert parse_scores("[2] = 7\n1: 3.5\n9: 10", count=3) == [3.5, 7.0, -1.0]


# ---------------------------------------------------------------
# The full graph
# ---------------------------------------------------------------
def test_full_pipeline_transform_retrieve_rerank_generate(settings):
    llm = FakeListChatModel(responses=[
        "documents",                           # route
        "How many days of paid leave?",        # transform: the follow-up, made standalone
        "1: 3\n2: 9\n3: 1",                    # rerank
        "You get 24 days of paid leave [1].",  # generate
    ])
    settings = settings.model_copy(update={
        "reranker": "llm", "top_k": 2, "fetch_k": 5})
    found = FixedRetriever(documents=passages("a", "b", "c"))
    result = graph_from_settings(found, llm, settings).invoke(
        {"question": "And how much of it is paid?", "history": [HumanMessage("Is there leave?")]})
    assert result["queries"] == ["How many days of paid leave?"]
    assert len(result["documents"]) == 2
    assert result["documents"][0].metadata["rerank_score"] == 9
    assert result["answer"] == "You get 24 days of paid leave [1]."


# ---------------------------------------------------------------
# Parent documents and contextual chunks
# ---------------------------------------------------------------
def test_header_context_names_the_document_and_section():
    chunk = doc("Up to 5 unused days can be carried over.", title="Employee Handbook",
                section="Leave Policy > Paid Leave")
    [contextual] = add_headers([chunk])
    assert contextual.page_content.startswith("Employee Handbook › Leave Policy > Paid Leave\n\n")
    assert contextual.page_content.endswith(chunk.page_content)
    assert contextual.metadata["context"] == "Employee Handbook › Leave Policy > Paid Leave\n\n"


def test_llm_context_is_written_per_chunk():
    chunks = [doc("Up to 5 days carry over."), doc("Sick leave is 12 days.")]
    llm = FakeListChatModel(responses=["About paid leave carry-over.", "About sick leave."])
    result = add_llm_context(chunks, [doc("The whole handbook...")], llm)
    assert [c.page_content.split("\n\n")[0] for c in result] == [
        "About paid leave carry-over.", "About sick leave."]


# ---------------------------------------------------------------
# The experiment
# ---------------------------------------------------------------
def test_every_expected_answer_is_in_the_sample_documents():
    text = " ".join(" ".join(d.page_content.split()) for d in load_path(SAMPLE)).lower()
    questions = json.loads((ROOT / "data" / "eval" / "retrieval_questions.json").read_text("utf-8"))
    missing = [q["expect"] for q in questions if " ".join(q["expect"].split()).lower() not in text]
    assert missing == []


def test_a_follow_up_is_rewritten_and_a_first_question_costs_no_call():
    history = [HumanMessage("Do you have an office in Berlin?"), AIMessage("Yes.")]
    llm = ScriptedLLM(replies=["Is there parking at the Berlin office?"])
    assert standalone_question(llm, "and parking?", history) == \
        "Is there parking at the Berlin office?"
    assert standalone_question(ScriptedLLM(replies=[]), "Is there parking?", []) == \
        "Is there parking?"


def test_the_reranker_follows_the_setting(settings):
    llm = ScriptedLLM(replies=[])
    assert get_reranker(settings.model_copy(update={"reranker": "none"}), llm) is None
    assert isinstance(get_reranker(settings, llm), LLMReranker)
