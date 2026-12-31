import operator
from typing import Annotated, Literal, TypedDict

from langchain_core.documents import Document
from langchain_core.messages import BaseMessage

from app.store.scope import Scope


class ChatState(TypedDict, total=False):
    """What the steps share. A node returns only the keys it changes; LangGraph merges them."""

    # ---- from the caller ----
    question: str
    history: list[BaseMessage]  # earlier turns of the conversation
    scope: Scope  # what may be searched: a workspace, and groups inside it

    # ---- filled along the way ----
    guard: dict  # "guard_input": {"blocked": None or "injection"..., "reason", "by"}
    route: Literal["documents", "chat", "blocked"]
    search_question: str  # "transform": the question, made standalone
    queries: list[str]  # "transform" (or "retry"): what to search for
    attempts: int  # "retrieve": how many times the documents were searched
    documents: list[Document]  # the passages
    grade: dict  # "grade": {"relevant": 1, "total": 4, "reason": "..."}

    # ---- the result ----
    answer: str
    answerable: bool  # False when the passages don't contain the answer
    citations: list[dict]  # passage, source, quote, verified
    model: str  # the model that wrote the answer
    warnings: list[str]  # "guard_output": what it took out, and grounding problems
    # A reducer: a node returns only its new lines, and LangGraph appends them.
    actions: Annotated[list[str], operator.add]  # what happened, step by step
