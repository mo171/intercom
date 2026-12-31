"""
The API's contract: every request body and every response, as Pydantic models.

A bad request never reaches our code: FastAPI answers 422 with the reason (errors.py has the
shape). The website depends on these classes, so add fields freely, but rename or remove them
with care.
"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.generation.generator import Kind
from app.generation.prompts import Sender
from app.graph.state import Outcome, Reason


# ---------------------------------------------------------------
# POST /v1/answer
# ---------------------------------------------------------------
class Message(BaseModel):
    """One earlier message, with its real sender."""

    model_config = ConfigDict(extra="forbid")

    sender: Sender
    text: str = Field(max_length=20_000)


class AnswerRequest(BaseModel):
    """One visitor message, with the conversation before it: the server remembers nothing."""

    # An unknown field is an error, not ignored: {"workspace_id": ...} chooses nothing here
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=20_000)
    history: list[Message] = Field(default=[], max_length=50,
                                   description="Oldest first, without the message itself")
    agent_name: str = Field(min_length=1, max_length=120)
    business_name: str = Field(min_length=1, max_length=120)
    can_answer: bool = Field(True, description="False: the plan's AI replies are used up. Small "
                                               "talk still works, questions go to a person")
    citations: bool = Field(False, description="Put [1] markers in the text")


class CitationOut(BaseModel):
    number: int = Field(description="The [1] in the text, when markers are on")
    passage: int = Field(description="Which of `passages` it comes from (their number)")
    quote: str = Field(description="Copied from the passage, and checked. Several from the same "
                                   "passage are on separate lines")


class PassageOut(BaseModel):
    """A passage the answer was, or would have been, written from."""

    number: int
    chunk_id: str | None
    source_id: str | None
    source: str = Field(description="The source's name")
    section: str | None = None
    page: int | None = Field(None, description="Counted from 1")
    content_type: Literal["text", "table", "image"] = "text"
    relevance: float | None = Field(None, description="0 to 1")


class StepOut(BaseModel):
    node: str
    ms: float


class UsageOut(BaseModel):
    """What this took. The embedding of the question is not counted."""

    latency_ms: float
    first_text_ms: float | None = Field(None, description="Until the visitor could read a word")
    model_calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: float = Field(description="At paid prices (app/usage/prices.py)")
    steps: list[StepOut]


class AnswerDone(BaseModel):
    """How the message ended."""

    outcome: Outcome
    reason: Reason | None = Field(None, description="Why a person takes over")
    detail: str = Field("", description="The same in words, for the team. Never for the visitor")
    kind: Kind = Field(description="What the message was")
    text: str = Field("", description="The whole reply. Empty for a handoff")
    citations: list[CitationOut] = Field([], description="Always sent, also with markers off")
    passages: list[PassageOut] = []
    searches: list[str] = Field([], description="What was searched for")
    actions: list[str] = Field([], description="What happened, step by step")
    model: str | None = None
    usage: UsageOut
    request_id: str = Field(description="From the pass. Also in the logs")


# ---------------------------------------------------------------
# POST /v1/suggest
# ---------------------------------------------------------------
class SuggestRequest(BaseModel):
    """A visitor's message that a team member is about to answer."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=8_000)
    history: list[Message] = Field(default=[], max_length=50)
    agent_name: str = Field(min_length=1, max_length=120)
    business_name: str = Field(min_length=1, max_length=120)


class SuggestDone(BaseModel):
    text: str
    passages: list[PassageOut] = []
    model: str | None = None
    usage: UsageOut
    request_id: str


# ---------------------------------------------------------------
# POST /v1/suggested-questions
# ---------------------------------------------------------------
class QuestionsOut(BaseModel):
    questions: list[str]


# ---------------------------------------------------------------
# POST /v1/ingest
# ---------------------------------------------------------------
class IngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # {"workspace_id": ...} is an error, not ignored

    source_id: UUID
    will_retry: bool = Field(False, description="The caller tries again after a passing failure, "
                                               "so the owner is told to wait")


class IngestResult(BaseModel):
    status: Literal["ready", "failed", "replaced"] = Field(
        description="replaced: a newer run or a delete won, so this one saved nothing")
    chunks: int = 0
    embedded: int = Field(0, description="Passages that were new: the rest kept their vectors")
    error: str | None = Field(None, description="Why it failed, in words for the owner")
    retry: bool = Field(False, description="True: the same request may work later")
    notes: list[str] = Field([], description="What was left out, in words for the owner")


# ---------------------------------------------------------------
# GET /health and GET /health/ready
# ---------------------------------------------------------------
class Health(BaseModel):
    status: Literal["ok"] = "ok"
    version: str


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
