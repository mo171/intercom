"""The model calls: one small function each. The answer has its own file (answer.py)."""

import base64
import re
from collections.abc import Sequence
from typing import Literal, TypeVar

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import Runnable
from langchain_core.utils.json import parse_json_markdown
from pydantic import BaseModel, Field, ValidationError

from app.generation.prompts import (
    DESCRIBE_IMAGE,
    SQL_PROMPT,
    Persona,
    Turn,
    conversation_text,
    fenced,
    format_context,
    get_prompt,
    name,
    questions_text,
    script,
)

MAX_QUESTIONS = 3
PASSAGE_CHARS = 2_500  # while choosing, a longer passage is cut. A complete table still fits

Kind = Literal["support_question", "small_talk", "human_request", "off_topic"]

Reply = TypeVar("Reply", bound=BaseModel)


class BadReply(ValueError):
    """The model's reply isn't what we asked for."""


# ---------------------------------------------------------------
# Structured replies
# ---------------------------------------------------------------
def structured(llm: BaseChatModel, prompt_name: str, schema: type[BaseModel]) -> Runnable:
    """prompt → model, which must reply with JSON of this shape. The API itself enforces it."""
    return get_prompt(prompt_name) | llm.bind(response_mime_type="application/json",
                                              response_json_schema=schema.model_json_schema())


def read_reply(text: str, schema: type[Reply]) -> Reply:
    try:
        return schema.model_validate(parse_json_markdown(text))
    except (ValueError, ValidationError, TypeError) as error:
        raise BadReply(f"unreadable {schema.__name__} reply") from error


def people(persona: Persona) -> dict[str, str]:
    return {"agent": name(persona.agent), "business": name(persona.business)}


# ---------------------------------------------------------------
# 1. Understand
# ---------------------------------------------------------------
class Understood(BaseModel):
    kind: Kind
    questions: list[str] = Field(description="What to look up. Empty unless support_question")
    needs_every_row: bool = Field(description="Counting, totals, rankings, 'all that...'")
    reply: str = Field(description="Only for small_talk and off_topic, otherwise empty")


async def understand(llm: BaseChatModel, persona: Persona, history: Sequence[Turn],
                     message: str) -> Understood:
    """What the message is, and what to search for.

    An unreadable reply counts as a question: searching and handing off is safer than declining
    a customer."""
    reply = await structured(llm, "understand", Understood).ainvoke({
        **people(persona), "conversation": conversation_text(history),
        "message": fenced(message), "script": script(message)})
    try:
        found = read_reply(reply.text, Understood)
    except BadReply:
        return Understood(kind="support_question", questions=[message], needs_every_row=False,
                          reply="")
    questions = [q.strip() for q in found.questions if q.strip()][:MAX_QUESTIONS]
    if found.kind == "support_question":
        found.questions = questions or [message]
    else:
        found.questions = []
    return found


# ---------------------------------------------------------------
# 2. Choose
# ---------------------------------------------------------------
class Helpful(BaseModel):
    number: int = Field(description="The passage's number")
    score: int = Field(description="0 to 10")


class Choice(BaseModel):
    helpful: list[Helpful] = Field(description="The passages that help, best first")
    search_again: str = Field(description="Another search query, only when nothing helps")


async def choose(llm: BaseChatModel, questions: Sequence[str], documents: Sequence[Document],
                 *, top_k: int, min_score: float) -> tuple[list[Document], str]:
    """(the passages that help, best first; another query to try when there are none).

    An unreadable reply keeps the search's own order: the answer step still decides whether
    these passages are enough."""
    reply = await structured(llm, "choose", Choice).ainvoke({
        "questions": questions_text(questions),
        "passages": format_context(documents, PASSAGE_CHARS)})
    try:
        choice = read_reply(reply.text, Choice)
    except BadReply:
        return list(documents[:top_k]), ""
    scores: dict[int, int] = {}
    for item in choice.helpful:
        if 1 <= item.number <= len(documents) and item.score >= min_score:
            scores.setdefault(item.number, min(item.score, 10))
    best = sorted(scores, key=lambda n: -scores[n])[:top_k]  # stable: ties keep the model's order
    kept = [documents[n - 1].model_copy(update={
        "metadata": {**documents[n - 1].metadata, "relevance": scores[n]}}) for n in best]
    return kept, "" if kept else " ".join(choice.search_again.split())[:300]


# ---------------------------------------------------------------
# Questions to tap before typing
# ---------------------------------------------------------------
SAMPLE_CHARS = 24_000


class Suggestions(BaseModel):
    questions: list[str]


async def suggest_questions(llm: BaseChatModel, documents: Sequence[Document], *, count: int = 4,
                            length: int = 80) -> list[str]:
    reply = await structured(llm, "suggested_questions", Suggestions).ainvoke({
        "count": count, "length": length, "passages": format_context(documents)[:SAMPLE_CHARS]})
    questions: dict[str, str] = {}
    for question in read_reply(reply.text, Suggestions).questions:
        question = " ".join(question.split()).strip("\"'“”")
        if question and len(question) <= length:
            questions.setdefault(question.lower(), question)
    return list(questions.values())[:count]


# ---------------------------------------------------------------
# Parked for version 2: text-to-SQL
# ---------------------------------------------------------------
def write_sql(llm: BaseChatModel, question: str, schema: str, feedback: str = "") -> str:
    """Text-to-SQL: the question + the schema → one SELECT ("NONE" if it can't be done).
    feedback: the previous query and its error, so the model can fix it."""
    chain = SQL_PROMPT | llm | StrOutputParser()
    reply = chain.invoke({"question": question, "schema": schema, "feedback": feedback})
    fenced = re.search(r"```(?:sql)?\s*(.*?)```", reply, re.DOTALL | re.IGNORECASE)
    return (fenced.group(1) if fenced else reply).strip()


# ---------------------------------------------------------------
# Ingestion: pictures → words
# ---------------------------------------------------------------
def describe_image(llm: BaseChatModel, image: bytes, mime: str, context: str) -> str:
    """A vision model reads the image and writes what it shows. "" = nothing worth keeping.

    The image travels inside the message as a data URL ("data:image/png;base64,...").
    It is the same chat model API: a message's content can be a LIST of parts,
    text and images."""
    url = f"data:{mime};base64,{base64.b64encode(image).decode('ascii')}"
    message = HumanMessage(content=[
        {"type": "text", "text": DESCRIBE_IMAGE.human.format(context=context)},
        {"type": "image_url", "image_url": {"url": url}},
    ])
    reply = llm.invoke([SystemMessage(DESCRIBE_IMAGE.system), message])
    text = reply.text  # .content can be a list of parts
    return "" if text.strip().upper().startswith("SKIP") else text.strip()
