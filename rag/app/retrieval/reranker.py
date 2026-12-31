"""
Reranking: fetch many candidates cheaply, then score each one CAREFULLY and keep the best.

    retrieve (fast, approximate)            rerank (slower, precise)
    20 candidates ────────────────────────► best 4 ──► the LLM

Why is the reranker more precise? A vector search compares two vectors made SEPARATELY
(the question's and the chunk's). A reranker reads the question and the chunk TOGETHER,
so it can tell "mentions parking" from "answers the parking question".

RERANKER=llm: the LLM rates every candidate 0-10, in one call per question.
RERANKER=none: keep the first top_k candidates, free.
"""

import re
from typing import Protocol

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser

from app.config import Settings
from app.generation.prompts import RERANK_PROMPT

PASSAGE_CHARS = 700  # each candidate is cut to this length in the prompt (keeps it small)


class Reranker(Protocol):
    def rerank(self, question: str, documents: list[Document], top_n: int) -> list[Document]:
        """Return the `top_n` most relevant documents, best first."""
        ...


def with_score(doc: Document, score: float) -> Document:
    return Document(page_content=doc.page_content, id=doc.id,
                    metadata={**doc.metadata, "rerank_score": round(float(score), 3)})


def best_first(documents: list[Document], scores: list[float], top_n: int) -> list[Document]:
    ranked = sorted(zip(scores, range(len(documents)), strict=True), reverse=True)
    return [with_score(documents[i], score) for score, i in ranked[:top_n]]


class LLMReranker:
    """Ask the LLM to rate ALL candidates in one call ("listwise"): one call, not twenty."""

    def __init__(self, llm: BaseChatModel):
        self.chain = RERANK_PROMPT | llm | StrOutputParser()

    def rerank(self, question: str, documents: list[Document], top_n: int) -> list[Document]:
        if len(documents) <= 1:
            return documents[:top_n]
        passages = "\n\n".join(
            f"[{i}] {doc.page_content[:PASSAGE_CHARS]}" for i, doc in enumerate(documents, 1)
        )
        reply = self.chain.invoke({"question": question, "passages": passages})
        scores = parse_scores(reply, len(documents))
        if scores is None:  # the reply could not be read: keep the search order
            return documents[:top_n]
        return best_first(documents, scores, top_n)


def parse_scores(reply: str, count: int) -> list[float] | None:
    """Read lines like "3: 8" into a score per passage. Passages the LLM skipped get -1."""
    scores = [-1.0] * count
    found = False
    for number, score in re.findall(r"\[?(\d+)\]?\s*[:=\-]\s*(\d+(?:\.\d+)?)", reply):
        if 1 <= int(number) <= count:
            scores[int(number) - 1] = float(score)
            found = True
    return scores if found else None


def get_reranker(settings: Settings, llm: BaseChatModel) -> Reranker | None:
    """The reranker chosen by RERANKER (None = no reranking)."""
    return LLMReranker(llm) if settings.reranker == "llm" else None
