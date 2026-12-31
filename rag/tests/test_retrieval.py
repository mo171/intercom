"""Keyword search, rank merging and contextual chunks.

Everything runs offline: fake embeddings, and a fake LLM that replies from a script.
"""

import json

from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models import FakeListChatModel

from app.config import ROOT
from app.ingestion.contextual import add_headers, add_llm_context
from app.ingestion.loaders import load_path
from app.retrieval.keywords import BM25, reciprocal_rank_fusion, tokenize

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
