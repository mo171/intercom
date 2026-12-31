"""
One function per step of the graph.

Each `make_*` function receives what the step needs (a retriever, an LLM) and returns the
node itself: a function `state → updates`. So a step is easy to test: pass in fakes, call
it, check what it returns.
"""

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.retrievers import BaseRetriever

from app.generation.citations import check_citations
from app.generation.generator import (
    NO_ANSWER,
    chat_reply,
    classify_question,
    generate_answer,
    grade_documents,
    retry_query,
)
from app.graph.state import ChatState
from app.retrieval.query_transform import standalone_question
from app.retrieval.reranker import Reranker
from app.retrieval.retriever import retrieve as retrieve_chunks


def count(n: int, word: str) -> str:
    """count(1, "page") → "1 page" · count(4, "page") → "4 pages" (for the actions log)."""
    return f"{n} {word}" + ("" if n == 1 else "s")


def model_name(llm: BaseChatModel) -> str:
    name = getattr(llm, "model_name", "") or getattr(llm, "model", "") or type(llm).__name__
    return name.removeprefix("models/")


def make_route_node(llm: BaseChatModel):
    def route(state: ChatState) -> dict:
        """Small talk, or something to look up?"""
        chosen = classify_question(llm, state["question"], state.get("history"))
        return {"route": chosen, "actions": [f"route → {chosen}"]}

    return route


def make_chat_node(llm: BaseChatModel):
    def chat(state: ChatState) -> dict:
        """Reply to small talk. No documents needed."""
        return {"answer": chat_reply(llm, state["question"], state.get("history")),
                "documents": []}

    return chat


def make_transform_node(llm: BaseChatModel):
    def transform(state: ChatState) -> dict:
        """Turn a follow-up into a question that can be searched on its own."""
        question = standalone_question(llm, state["question"], state.get("history"))
        return {"search_question": question, "queries": [question]}

    return transform


def make_retrieve_node(retriever: BaseRetriever):
    def retrieve(state: ChatState) -> dict:
        """Search the documents (only the chunks the filters allow)."""
        query = (state.get("queries") or [state["question"]])[0]
        documents = retrieve_chunks(retriever, query, state.get("filters"))
        return {"documents": documents, "attempts": state.get("attempts", 0) + 1,
                "actions": [f'search documents: "{query}" → '
                            f"{count(len(documents), 'candidate')}"]}

    return retrieve


def make_rerank_node(reranker: Reranker | None = None, top_k: int | None = None):
    def rerank(state: ChatState) -> dict:
        """Keep the best top_k candidates (reranked, if a reranker is set)."""
        documents = state["documents"]
        question = state.get("search_question") or state["question"]
        if reranker is not None and top_k is not None:
            documents = reranker.rerank(question, documents, top_k)
        elif top_k is not None:
            documents = documents[:top_k]
        return {"documents": documents}

    return rerank


def context_is_weak(documents: list[Document], min_relevance: float | None) -> bool:
    """True when nothing was found, or when even the best chunk scored below min_relevance."""
    if not documents:
        return True
    scores = [d.metadata.get("rerank_score") for d in documents]
    if min_relevance is None or None in scores:
        return False  # no scores to judge by: let the LLM decide
    return max(scores) < min_relevance


def make_grade_node(llm: BaseChatModel, min_relevance: float | None = None):
    def grade(state: ChatState) -> dict:
        """Keep only the passages that help answer the question.

        Too weak to bother (nothing found, or every reranker score below MIN_RELEVANCE)?
        Then nothing is relevant, and no LLM call is needed to say so.
        """
        documents = state["documents"]
        question = state.get("search_question") or state["question"]
        if context_is_weak(documents, min_relevance):
            relevant, reason = [], "nothing found, or nothing scored above MIN_RELEVANCE"
        else:
            grades = grade_documents(llm, question, documents)
            relevant, reason = grades.relevant, grades.reason
        kept = [documents[n - 1] for n in relevant]
        return {"documents": kept,
                "grade": {"relevant": len(kept), "total": len(documents), "reason": reason},
                "actions": [f"grade → {len(kept)} of {len(documents)} passages relevant"
                            + (f": {reason}" if reason else "")]}

    return grade


def make_pick_after_grade(max_retries: int):
    def pick_after_grade(state: ChatState) -> str:
        """Something relevant: answer. Nothing: search again, then give up."""
        if not state["documents"] and state.get("attempts", 1) <= max_retries:
            return "retry"
        return "generate"  # without passages it says it doesn't know, with no LLM call

    return pick_after_grade


def make_retry_node(llm: BaseChatModel):
    def retry(state: ChatState) -> dict:
        """Write a different search query; the edge goes back to retrieve."""
        question = state.get("search_question") or state["question"]
        query = retry_query(llm, question, state.get("queries") or [question])
        return {"queries": [query], "actions": [f'retry → new query "{query}"']}

    return retry


def make_generate_node(llm: BaseChatModel, min_relevance: float | None = None):
    def generate(state: ChatState) -> dict:
        """Answer from the chunks as a RagAnswer, then check its citations.

        Weak context → "I don't know" WITHOUT calling the LLM: a model handed passages
        tends to answer from them even when they are off-topic.
        """
        documents = state["documents"]
        if context_is_weak(documents, min_relevance):
            return {"answer": NO_ANSWER, "answerable": False, "citations": []}
        result = generate_answer(llm, state["question"], documents, state.get("history"))
        return {"answer": result.answer, "answerable": result.answerable,
                "citations": check_citations(result, documents), "model": model_name(llm)}

    return generate
