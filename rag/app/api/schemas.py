"""
The API's contract: every request body and every response, as Pydantic models.

FastAPI uses these models three ways:

    1. Validate what comes in: a bad request never reaches our code. FastAPI answers
       422 with the reason (see errors.py for the shape of that answer).
    2. Shape what goes out: response_model drops anything not declared here, so an
       internal field can't leak by accident.
    3. Document it: the OpenAPI page at /docs is generated from these classes.

Changing a field here changes the contract. Clients (the UI in Section 7, scripts,
other teams) depend on it, so add fields freely but rename or remove them with care.
"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------
# POST /chat and POST /chat/stream
# ---------------------------------------------------------------
class Message(BaseModel):
    """One earlier turn of the conversation."""

    role: Literal["user", "assistant"]
    content: str = Field(max_length=20_000)


class ChatRequest(BaseModel):
    """One question, with the conversation so far: the server remembers nothing."""

    # An unknown field is an error, not ignored: {"workspace_id": ...} chooses nothing here
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=4_000, examples=["How many days of PTO?"])
    history: list[Message] = Field(default_factory=list, max_length=50)


class CitationOut(BaseModel):
    passage: int = Field(description="Which source the quote comes from: sources[passage-1]")
    source: str = Field(examples=["northwind_employee_handbook.md — Leave > Annual leave"])
    quote: str
    verified: bool | None = Field(description="True: the quote is in the passage. "
                                              "False: it is not. None: no quote given")


class SourceOut(BaseModel):
    """One passage the answer was written from."""

    number: int = Field(description="The [n] used in the answer and in citations")
    source: str = Field(examples=["northwind_employee_handbook.md"])
    label: str = Field(examples=["northwind_employee_handbook.md — Leave > Annual leave"])
    section: str | None = None
    page: int | None = Field(None, description="1-based page number (PDF)")
    text: str = Field("", description="The passage itself, as the LLM saw it")
    relevance: float | None = Field(None, description="The reranker's score, if it ran")
    content_type: Literal["text", "table", "image"] = Field(
        "text", description="Section 10: a passage of text, a table, or an image's description")
    suspicious: str | None = Field(None, description="Section 14: why the ingestion scan "
                                   "flagged this passage (instructions aimed at an AI)")


class StepOut(BaseModel):
    node: str
    ms: float


class UsageOut(BaseModel):
    """Section 15: what this answer cost, and where the time went."""

    latency_ms: float = Field(description="The whole graph, start to end")
    model_calls: int
    input_tokens: int
    output_tokens: int
    cached_tokens: int = Field(0, description="Input tokens billed at the cached price")
    cost_usd: float = Field(description="From the price table (app/usage/prices.py); the "
                                        "embedding of the question is not counted")
    models: dict[str, float] = Field({}, description="Cost per model")
    steps: list[StepOut] = Field([], description="Each node's time, in the order they ended")


class ChatResponse(BaseModel):
    answer: str
    route: Literal["chat", "documents", "database", "web", "agent", "blocked"] = Field(
        description="chat: answered directly · documents / database / web: where the "
                    "router looked · agent: the agent chose its tools (Section 9) · "
                    "blocked: the input guard refused the message (Section 14)")
    answerable: bool = Field(description="False: the documents don't contain the answer")
    citations: list[CitationOut] = []
    sources: list[SourceOut] = []
    queries: list[str] = Field([], description="What was searched for, after the transform")
    actions: list[str] = Field([], description="Section 9: what the graph did, step by step",
                               examples=[["route → documents", "grade → 0 of 4 passages "
                                          "relevant", "retry → new query \"...\""]])
    # Section 14: guardrails
    warnings: list[str] = Field([], description="What the output guard took out, and "
                                "grounding problems (numbers not in the passages...)")
    blocked: Literal["injection", "harmful", "private_data"] | None = Field(
        None, description="Why the input guard refused the message (route = blocked)")
    model: str | None = Field(None, description="The model that wrote the answer")
    usage: UsageOut | None = None
    request_id: str | None = Field(None, description="This answer's id, also in the logs")


# ---------------------------------------------------------------
# POST /ingest
# ---------------------------------------------------------------
class IngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # {"workspace_id": ...} is an error, not ignored

    source_id: UUID


class IngestResult(BaseModel):
    status: Literal["ready", "failed", "replaced"] = Field(
        description="replaced: a newer run or a delete won, so this one saved nothing")
    chunks: int = 0
    embedded: int = Field(0, description="Passages that were new: the rest kept their vectors")
    error: str | None = Field(None, description="Why it failed, in words for the owner")
    retry: bool = Field(False, description="True: the same request may work later")


# ---------------------------------------------------------------
# Section 11: who is signed in
# ---------------------------------------------------------------
class UserOut(BaseModel):
    id: str = Field(examples=["northwind:alice"])
    tenant: str = Field(examples=["northwind"])
    name: str = Field(examples=["alice"])
    role: Literal["admin", "member"]
    groups: list[str] = Field(description="The document groups they may read",
                              examples=[["everyone", "hr"]])


class TokenOut(BaseModel):
    """POST /auth/token: send it as `Authorization: Bearer <access_token>`."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Seconds until it expires: then ask for a new one")
    user: UserOut


# ---------------------------------------------------------------
# GET /health and GET /health/ready
# ---------------------------------------------------------------
class Health(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    auth: Literal["off", "on"] = Field("off", description="Section 11: on = sign in first")


class Readiness(BaseModel):
    status: Literal["ready", "not ready"]
    checks: dict[str, str] = Field(examples=[{"database": "ok"}])


# ---------------------------------------------------------------
# Every error, from every endpoint, has this one shape
# ---------------------------------------------------------------
class ErrorDetail(BaseModel):
    code: str = Field(examples=["unsupported_file_type"])
    message: str
    request_id: str | None = None
    details: list[dict] | None = None  # validation errors: which field, and what's wrong


class ErrorResponse(BaseModel):
    error: ErrorDetail
