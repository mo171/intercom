"""
Writing the answer. The model fills in a form, in this order:

    quotes      the evidence, copied from the passages
    missing     what was asked that they don't state
    can_answer  true only when nothing is missing
    answer      the text

So by the time the first word of the answer arrives, everything needed to decide "can ALL of it
be answered?" is already there. Until then nothing is shown. After that the text goes out
sentence by sentence, each one checked first (app/guardrails/answer_check.py):

    '{"quotes": [...], "missing": "", "can_answer": true, "answer": "You have 30 days [2]. Ret'
                                                                    └── checked, shown ──┘└ waits
"""

import re
from collections.abc import Callable, Sequence
from contextlib import aclosing
from dataclasses import dataclass, field

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.utils.json import parse_partial_json
from pydantic import BaseModel, Field, ValidationError

from app.generation.citations import quote_in
from app.generation.generator import BadReply, people, read_reply, structured
from app.generation.prompts import (
    Persona,
    Turn,
    conversation_text,
    fenced,
    format_context,
    get_prompt,
    is_partial_table,
    questions_text,
    script,
)
from app.guardrails.answer_check import AnswerCheck, NotBacked


class Quote(BaseModel):
    passage: int = Field(description="The passage's number")
    quote: str = Field(description="Copied exactly from that passage, under 25 words")


class Draft(BaseModel):
    # The order matters: the model writes the fields in this order.
    quotes: list[Quote] = Field(description="The evidence for each thing the visitor asked")
    missing: str = Field(description="What was asked that the passages don't state, or empty")
    can_answer: bool = Field(description="True only when nothing is missing")
    answer: str = Field(description="The reply. Empty when can_answer is false")


BEFORE_ANSWER = {"quotes", "missing", "can_answer"}


class CannotAnswer(Exception):
    """This goes to a person. The message says why, for the team."""


@dataclass
class Written:
    """An answer that passed every check."""

    text: str
    citations: list[dict] = field(default_factory=list)  # number, passage, quote


# ---------------------------------------------------------------
# From sentences to what the visitor reads
# ---------------------------------------------------------------
# A sentence is over at .!? or । followed by a space, or at a line break.
SENTENCE_END = re.compile(r"[.!?।…][\"'”’)*_]*(?:\s*\[[\d,\s]+\])*\s+|\n+")
MARKERS = re.compile(r"\s*\[\d[\d,\s]*\](?:\s*\[\d[\d,\s]*\])*(?!\()")  # [1] or [1][2] or [1, 2]


def real_breaks(text: str) -> str:
    """Models sometimes escape twice, and a visitor would read a backslash and an n."""
    return text.replace("\\r\\n", "\n").replace("\\n", "\n")


class Writer:
    """Checks and releases the answer one sentence at a time.

    Markers are renumbered as they appear, so a visitor reads [1], [2]... and not the numbers
    our search happened to give. With citations off they are taken out."""

    def __init__(self, evidence: dict[int, str], check: AnswerCheck, *, markers: bool,
                 say: Callable[[str], None]):
        self.evidence, self.check, self.markers, self.say = evidence, check, markers, say
        self.numbers: dict[int, int] = {}  # passage → the number shown
        self.read = 0  # how much of the model's answer was handled
        self.shown = ""

    def feed(self, answer: str) -> None:
        """The answer so far: release every sentence that is finished."""
        answer = real_breaks(answer)
        while end := SENTENCE_END.search(answer, self.read):
            self._release(answer[self.read:end.end()])
            self.read = end.end()

    def finish(self, answer: str) -> Written:
        self.feed(answer)
        self._release(real_breaks(answer)[self.read:].rstrip())
        text = self.shown.strip()
        if not MARKERS.sub("", text).strip():
            raise CannotAnswer("the model wrote no answer")
        if not self.numbers:  # quoted, but no marker in the text
            self.numbers = {passage: n for n, passage in enumerate(self.evidence, start=1)}
        return Written(text, [{"number": number, "passage": passage,
                               "quote": self.evidence[passage]}
                              for passage, number in self.numbers.items()])

    def _release(self, sentence: str) -> None:
        plain = MARKERS.sub("", sentence)
        self.check.sentence(plain, starts_line=not self.shown or self.shown.endswith("\n"))
        text = MARKERS.sub(self._marker, sentence)
        if not self.shown or self.shown[-1].isspace():
            text = text.lstrip(" ")
        if text:
            self.shown += text
            self.say(text)

    def _marker(self, match: re.Match) -> str:
        shown = ""
        for passage in dict.fromkeys(int(n) for n in re.findall(r"\d+", match.group(0))):
            if passage in self.evidence:  # a marker without a true quote proves nothing
                shown += f"[{self.numbers.setdefault(passage, len(self.numbers) + 1)}]"
        return f" {shown}" if shown and self.markers else ""


# ---------------------------------------------------------------
# The decision, then the text
# ---------------------------------------------------------------
MAX_QUOTES = 4  # from one passage


def decide(quotes: Sequence[Quote], missing: str, can_answer: bool,
           documents: Sequence[Document], needs_every_row: bool = False) -> dict[int, str]:
    """The evidence if all of it can be answered: passage → its quotes, one per line.
    Raises CannotAnswer.

    A count or a ranking read off a part of a table is wrong, and looks right: every number in it
    is in a passage. The prompt forbids it and models still do it, so it is checked here."""
    missing = " ".join(missing.split())[:200]
    if missing or not can_answer:
        raise CannotAnswer(f"not covered: {missing or 'part of the question'}")
    evidence: dict[int, list[str]] = {}
    for item in quotes:
        if 1 <= item.passage <= len(documents) and quote_in(
                item.quote, documents[item.passage - 1].page_content):
            quote = " ".join(item.quote.split())
            quotes = evidence.setdefault(item.passage, [])
            if quote not in quotes and len(quotes) < MAX_QUOTES:
                quotes.append(quote)
    if not evidence:
        raise CannotAnswer("no quote could be found in the passages")
    if needs_every_row and any(is_partial_table(documents[n - 1]) for n in evidence):
        raise CannotAnswer("it needs every row of a table, and only some rows were found")
    return {passage: "\n".join(quotes) for passage, quotes in evidence.items()}


def partial(raw: str) -> dict:
    """The fields that have arrived so far."""
    text = raw.strip().removeprefix("```json").removeprefix("```").strip()
    try:
        data = parse_partial_json(text)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def as_draft(data: dict) -> Draft:
    try:
        return Draft.model_validate(data)
    except ValidationError as error:
        raise BadReply("unreadable Draft reply") from error


async def write_answer(llm: BaseChatModel, persona: Persona, history: Sequence[Turn],
                       message: str, questions: Sequence[str], documents: Sequence[Document],
                       *, redact_kinds: Sequence[str], markers: bool,
                       needs_every_row: bool = False,
                       started: Callable[[], None], say: Callable[[str], None]) -> Written:
    """Calls `started` once the whole question can be answered, then `say` for each checked piece.

    Raises CannotAnswer when it can't, or when a sentence fails its check. In that case text may
    already have been said: the caller must take it back."""
    check = AnswerCheck(documents, [message, *questions], redact_kinds)
    stream = structured(llm, "answer", Draft).astream({
        **people(persona), "conversation": conversation_text(history),
        "passages": format_context(documents), "message": fenced(message),
        "questions": questions_text(questions), "script": script(message)})
    raw, writer, refused = "", None, None

    def begin(draft: Draft) -> Writer:
        evidence = decide(draft.quotes, draft.missing, draft.can_answer, documents,
                          needs_every_row)
        started()
        return Writer(evidence, check, markers=markers, say=say)

    try:
        async with aclosing(stream):  # stop paying for the rest if a sentence fails
            async for chunk in stream:
                raw += chunk.text
                data = partial(raw)
                answer = data.get("answer")
                if refused or not isinstance(answer, str) or not data.keys() >= BEFORE_ANSWER:
                    continue
                if writer is None:
                    try:
                        writer = begin(as_draft(data))
                    except CannotAnswer as why:
                        refused = why  # nothing more is written: read on, so its cost counts
                        continue
                writer.feed(answer)
        if refused:
            raise refused
        draft = read_reply(raw, Draft)
        return (writer or begin(draft)).finish(draft.answer)
    except NotBacked as problem:
        raise CannotAnswer(str(problem)) from None
    except BadReply as problem:
        raise CannotAnswer("the model's reply could not be read") from problem


async def write_draft(llm: BaseChatModel, persona: Persona, history: Sequence[Turn],
                      message: str, documents: Sequence[Document], *,
                      say: Callable[[str], None]) -> str:
    """A reply for a team member to edit. It may be partial, and says so: a person reads it
    before anyone else does."""
    stream = (get_prompt("draft") | llm).astream({
        "business": people(persona)["business"], "conversation": conversation_text(history),
        "passages": format_context(documents) or "(nothing about this was found)",
        "message": fenced(message), "script": script(message)})
    text = ""
    async with aclosing(stream):
        async for chunk in stream:
            if chunk.text:
                text += chunk.text
                say(chunk.text)
    return real_breaks(text).strip()
