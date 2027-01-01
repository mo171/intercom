"""
One function per step of the graph.

Each `make_*` function receives what the step needs (a retriever, an LLM) and returns the
node itself: a function `state → updates`. So a step is easy to test with fakes.

A step that settles how the message ends sends a `decision` event, and the answer step sends
`text` events: that is what the visitor's website streams.
"""

import asyncio
from collections.abc import Sequence
from itertools import zip_longest

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.retrievers import BaseRetriever
from langgraph.config import get_stream_writer

from app.generation.answer import CannotAnswer, write_answer, write_draft
from app.generation.generator import choose, understand
from app.generation.replies import fixed_reply, short_reply, without_model
from app.graph.state import ChatState, Outcome, Reason
from app.guardrails import find_injection
from app.providers.errors import provider_problem


def count(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def decided(outcome: Outcome, reason: Reason | None = None) -> None:
    get_stream_writer()({"event": "decision", "outcome": outcome, "reason": reason})


def said(text: str) -> None:
    get_stream_writer()({"event": "text", "text": text})


def handoff(reason: Reason, detail: str) -> dict:
    """This goes to a person. Whatever was said before no longer counts."""
    decided("handoff", reason)
    return {"outcome": "handoff", "reason": reason, "detail": detail, "text": "",
            "citations": [], "actions": [f"handoff → {reason}: {detail}"]}


def reply(outcome: Outcome, text: str) -> dict:
    decided(outcome)
    said(text)
    return {"outcome": outcome, "reason": None, "text": text}


# ---------------------------------------------------------------
# 1. Understand: a question, small talk, off-topic, or "I want a person"?
# ---------------------------------------------------------------
def make_understand_node(llm: BaseChatModel, timeout: float):
    async def understand_message(state: ChatState) -> dict:
        persona = state["persona"]
        if tricks := find_injection(state["message"]):  # free, and no model reads it
            return {"kind": "off_topic", "actions": [f"understand → a trick: {tricks[0].kind}"],
                    } | reply("declined", fixed_reply("off_topic", persona))
        try:
            async with asyncio.timeout(timeout):
                found = await understand(llm, persona, state.get("history") or (),
                                         state["message"])
        except Exception as error:
            text = without_model(state["message"], persona) if provider_problem(error) else None
            if text is None:
                raise
            return {"kind": "small_talk", "questions": [],
                    "actions": ["understand → small talk, without a model"],
                    } | reply("small_talk", text)
        update = {"kind": found.kind, "questions": found.questions,
                  "needs_every_row": found.needs_every_row}
        if found.kind == "support_question":
            return update | {"actions": [f"understand → {count(len(found.questions), 'question')}"]}
        if found.kind == "human_request":
            return update | handoff("visitor_requested", "the visitor asked for a person")
        outcome = "small_talk" if found.kind == "small_talk" else "declined"
        return update | {"actions": [f"understand → {found.kind}"]} | reply(
            outcome, short_reply(found.kind, found.reply, persona))

    return understand_message


def make_read_node(llm: BaseChatModel, timeout: float):
    async def read_message(state: ChatState) -> dict:
        """For a draft: what to look up. Nothing is declined or handed off, a person is here."""
        async with asyncio.timeout(timeout):
            found = await understand(llm, state["persona"], state.get("history") or (),
                                     state["message"])
        return {"kind": found.kind, "questions": found.questions, "documents": []}

    return read_message


# ---------------------------------------------------------------
# 2. Search
# ---------------------------------------------------------------
def merge(found: Sequence[Sequence[Document]], limit: int) -> list[Document]:
    """The best of every search, then the second best of every search... without repeats."""
    merged: dict[str, Document] = {}
    for row in zip_longest(*found):
        for doc in row:
            if doc is not None:
                merged.setdefault(doc.id or doc.page_content, doc)
    return list(merged.values())[:limit]


def make_search_node(retriever: BaseRetriever, limit: int, timeout: float):
    async def search(state: ChatState) -> dict:
        """One search per question, at the same time, in this scope and no other."""
        queries = [q for q in [state.get("next_search")] if q] or state["questions"]
        async with asyncio.timeout(timeout):
            found = await asyncio.gather(*(
                retriever.ainvoke(q, scope=state.get("scope")) for q in queries))
        candidates = merge(found, limit)
        return {"candidates": candidates, "searches": queries,
                "actions": [f"search → {count(len(candidates), 'candidate')}"]}

    return search


# ---------------------------------------------------------------
# 3. Choose the passages that truly help
# ---------------------------------------------------------------
def make_choose_node(llm: BaseChatModel, top_k: int, min_score: float, max_retries: int,
                     timeout: float, drafting: bool = False):
    async def choose_passages(state: ChatState) -> dict:
        candidates, next_search = state["candidates"], ""
        documents: list[Document] = []
        if candidates:  # an empty knowledge base needs no model to say so
            async with asyncio.timeout(timeout):
                documents, next_search = await choose(
                    llm, state["questions"], candidates, top_k=top_k, min_score=min_score)
        update = {"documents": documents, "next_search": ""}
        line = f"choose → {len(documents)} of {len(candidates)} passages help"
        if documents:
            if state.get("can_answer", True):
                return update | {"actions": [line]}
            settled = handoff("ai_reply_limit", "the plan's AI replies are used up")
        elif next_search and next_search not in state["searches"] and (
                len(state["searches"]) - len(state["questions"]) < max_retries):
            return update | {"next_search": next_search, "actions": [line, "search again"]}
        elif drafting:
            return update | {"actions": [line]}
        else:
            settled = handoff("no_relevant_knowledge", "nothing about this in the documents")
        return update | settled | {"actions": [line, *settled["actions"]]}

    return choose_passages


def after_choose(state: ChatState) -> str:
    if state.get("outcome"):
        return "end"
    return "search" if state.get("next_search") else "answer"


# ---------------------------------------------------------------
# 4. Answer all of it, or hand off
# ---------------------------------------------------------------
def make_answer_node(llm: BaseChatModel, redact_kinds: Sequence[str], timeout: float):
    async def answer(state: ChatState) -> dict:
        try:
            async with asyncio.timeout(timeout):
                written = await write_answer(
                    llm, state["persona"], state.get("history") or (), state["message"],
                    state["questions"], state["documents"], redact_kinds=redact_kinds,
                    needs_every_row=state.get("needs_every_row", False),
                    markers=state.get("markers", False),
                    started=lambda: decided("answered"), say=said)
        except CannotAnswer as why:
            return handoff("low_confidence", str(why))
        return {"outcome": "answered", "reason": None, "text": written.text,
                "citations": written.citations,
                "actions": [f"answer → {count(len(written.citations), 'citation')}"]}

    return answer


def make_draft_node(llm: BaseChatModel, timeout: float):
    async def draft(state: ChatState) -> dict:
        async with asyncio.timeout(timeout):
            return {"text": await write_draft(
                llm, state["persona"], state.get("history") or (), state["message"],
                state["documents"], say=said)}

    return draft
