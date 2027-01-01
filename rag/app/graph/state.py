import operator
from collections.abc import Sequence
from typing import Annotated, Literal, TypedDict

from langchain_core.documents import Document

from app.generation.generator import Kind
from app.generation.prompts import Persona, Turn
from app.store.scope import Scope

# The four ways a message can end. The website uses the same words.
Outcome = Literal["answered", "small_talk", "declined", "handoff"]
Reason = Literal["visitor_requested", "no_relevant_knowledge", "low_confidence",
                 "ai_reply_limit"]


class ChatState(TypedDict, total=False):
    """What the steps share. A node returns only the keys it changes; LangGraph merges them."""

    # ---- from the caller ----
    message: str
    history: Sequence[Turn]  # earlier messages, with their real senders
    persona: Persona  # the agent's and the business's name
    scope: Scope  # what may be searched: a workspace, and groups inside it
    can_answer: bool  # False: the plan's AI replies are used up
    markers: bool  # show [1] in the text

    # ---- filled along the way ----
    kind: Kind  # "understand"
    questions: list[str]  # "understand": what the visitor asks, each one standalone
    needs_every_row: bool  # "understand": counting, totals, rankings (version 2: SQL answers it)
    searches: Annotated[list[str], operator.add]  # everything that was searched for
    next_search: str  # "choose": another query, when nothing helped
    candidates: list[Document]  # "search": what was found
    documents: list[Document]  # "choose": the passages that help, best first

    # ---- the result ----
    outcome: Outcome
    reason: Reason | None  # why it goes to a person
    detail: str  # the same in words, for the team: never shown to the visitor
    text: str
    citations: list[dict]  # number (as shown in the text), passage, quote
    # A reducer: a node returns only its new lines, and LangGraph appends them.
    actions: Annotated[list[str], operator.add]  # what happened, step by step
