"""Section 13: every fake the tests use, in ONE place.

This is the payoff of coding against LangChain's base classes. The app never asks for
"Gemini": it asks for a BaseChatModel, an Embeddings, a
VectorStore, a BaseRetriever. Anything that fits the base class drops in, so a test can
swap the paid, slow, random parts for free, fast, repeatable ones:

    real                      fake here               what the fake keeps
    ChatGoogleGenerativeAI    ScriptedLLM             the replies, in order; what it was asked
                              RuleLLM                 a reply chosen by what the prompt says
    GeminiEmbeddings          KeywordEmbeddings       similar words → similar vectors
    the hybrid retriever      FixedRetriever          the passages; the queries it got

A fake is only useful if it behaves like the real thing on what your code relies on.
tests/test_contracts.py runs the SAME checks on a fake and on the real provider.
"""

import asyncio
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any
from uuid import UUID

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.retrievers import BaseRetriever
from pydantic import Field

from app.generation.prompts import Persona
from app.ingestion.indexer import Indexer
from app.retrieval.retriever import ScopedRetriever
from app.store.files import StoredFile
from app.store.memory import MemoryStore


# ---------------------------------------------------------------
# What an LLM replies, written the way the app expects it
# ---------------------------------------------------------------
def understood_json(*questions: str, kind: str = "support_question", reply: str = "") -> str:
    """The first call's reply: understood_json("How long are returns?")."""
    return json.dumps({"kind": kind, "questions": list(questions), "reply": reply})


def choice_json(*numbers: int, search_again: str = "", score: int = 9) -> str:
    """Which passages help, best first: choice_json(2, 1)."""
    return json.dumps({"helpful": [{"number": n, "score": score} for n in numbers],
                       "search_again": search_again})


def answer_json(answer: str, *quotes: tuple[int, str], missing: str = "") -> str:
    """The answer form: answer_json("24 days [1].", (1, "24 days")). With `missing`, a refusal."""
    return json.dumps({"quotes": [{"passage": n, "quote": q} for n, q in quotes],
                       "missing": missing, "can_answer": not missing,
                       "answer": "" if missing else answer}, ensure_ascii=False)


def tool_call(name: str, call_id: str = "c1", **args) -> AIMessage:
    """An AI message that asks for one tool call (the agent, Section 9)."""
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": call_id}])


# ---------------------------------------------------------------
# Chat models
# ---------------------------------------------------------------
class NetworkBlocked(RuntimeError):
    """A unit test tried to reach another machine (tests/conftest.py blocks it)."""


class OutOfReplies(AssertionError):
    """The code asked the model more often than the test expected."""


def message_text(messages: list[BaseMessage]) -> str:
    return "\n".join(f"{m.type}: {m.content}" for m in messages)


PIECE = 7  # characters per streamed chunk


class ScriptedLLM(BaseChatModel):
    """Replies with `replies`, one per call, in order, and records every call.

        llm = ScriptedLLM(replies=["documents", answer_json("24 days [1].")])

    A reply may be text, an AIMessage (tool calls) or an exception, which is RAISED:
    a timeout on the first call, an answer on the second.

    Why not LangChain's FakeListChatModel? When it runs out of replies it starts over at
    the first one, silently. A graph that calls the model one time too many then gets a
    wrong reply instead of a failed test. This one fails, and says what it was asked.

    Streamed, a reply arrives a few characters at a time, as a real one does.
    """

    replies: list[Any]
    calls: list[list[BaseMessage]] = Field(default_factory=list)
    tools: list = Field(default_factory=list)  # what bind_tools was given (the agent)

    def _next(self, messages) -> AIMessage:
        if len(self.calls) >= len(self.replies):
            raise OutOfReplies(
                f"call {len(self.calls) + 1}, but the script has {len(self.replies)} "
                f"replies. It was asked:\n{message_text(messages)[-600:]}")
        self.calls.append(messages)
        reply = self.replies[len(self.calls) - 1]
        if isinstance(reply, BaseException):
            raise reply
        return reply if isinstance(reply, AIMessage) else AIMessage(str(reply))

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._next(messages))])

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        reply = self._next(messages)
        for start in range(0, len(reply.text), PIECE):
            yield ChatGenerationChunk(message=AIMessageChunk(reply.text[start:start + PIECE]))
        yield ChatGenerationChunk(message=AIMessageChunk(  # the usage comes last
            "", usage_metadata=reply.usage_metadata, response_metadata=reply.response_metadata))

    def bind_tools(self, tools, **kwargs):
        self.tools = list(tools)
        return self  # the tool calls themselves are in the script

    def with_structured_output(self, schema, **kwargs):
        raise NotImplementedError

    @property
    def prompts(self) -> list[str]:
        """What the model was shown, one string per call."""
        return [message_text(m) for m in self.calls]

    @property
    def unused(self) -> int:
        """Replies the code never asked for: often a sign a step was skipped."""
        return len(self.replies) - len(self.calls)

    @property
    def _llm_type(self) -> str:
        return "scripted"


class RuleLLM(BaseChatModel):
    """Picks its reply by what the prompt CONTAINS: rules = [(text, reply), ...].

    For tests where the order of the calls is not the point (a whole API request, many
    requests in threads). The first rule whose text is in the prompt wins.
    """

    rules: list[tuple[str, str]]
    default: str = ""
    calls: int = 0

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        self.calls += 1
        prompt = message_text(messages)
        reply = next((r for text, r in self.rules if text in prompt), self.default)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(reply))])

    def with_structured_output(self, schema, **kwargs):
        raise NotImplementedError

    @property
    def _llm_type(self) -> str:
        return "rules"


# ---------------------------------------------------------------
# Embeddings
# ---------------------------------------------------------------
STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for", "from", "has",
    "have", "how", "i", "in", "is", "it", "its", "many", "may", "much", "my", "of", "on", "or",
    "our", "per", "the", "their", "there", "this", "to", "was", "we", "what", "when", "where",
    "which", "who", "will", "with", "you", "your",
})


def words(text: str) -> list[str]:
    """Lowercase words, without stopwords, with a plural 's' removed: 'Offices' → 'office'."""
    found = re.findall(r"[a-z0-9]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
            for w in found if w not in STOPWORDS]


class KeywordEmbeddings(Embeddings):
    """Bag-of-words vectors: texts that share words point the same way.

    LangChain's DeterministicFakeEmbedding gives every text a RANDOM vector (seeded by the
    text). It is repeatable, but "parking" is no closer to "Is there parking?" than to
    "dress code", so a test can't check which chunk is found FIRST.
    Here each word adds 1 to one of `size` slots (picked by a hash), and the vector is
    scaled to length 1. Cosine similarity then measures shared words, so ranking tests mean
    something, with no network and no cost.

    What it does NOT know: meaning. "PTO" and "paid leave" share no word, so they are
    far apart here and close with a real model. Tests that need synonyms are live tests.
    """

    def __init__(self, size: int = 256):
        self.size = size

    def slot(self, word: str) -> int:
        return int.from_bytes(hashlib.blake2b(word.encode(), digest_size=4).digest()) % self.size

    def embed_query(self, text: str) -> list[float]:
        vector = [0.0] * self.size
        for word in words(text):
            vector[self.slot(word)] += 1.0
        norm = math.sqrt(sum(v * v for v in vector))
        if norm == 0:  # no words at all: any fixed direction (a zero vector breaks cosine)
            vector[0], norm = 1.0, 1.0
        return [v / norm for v in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(t) for t in texts]


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


# ---------------------------------------------------------------
# Retrieval and tools
# ---------------------------------------------------------------
class FixedRetriever(BaseRetriever):
    """Finds the same passages for every query, and remembers the queries.

    For tests about generation, routing or the API, where search is not the point."""

    documents: list[Document] = Field(default_factory=list)
    queries: list[str] = Field(default_factory=list)

    def _get_relevant_documents(self, query, *, run_manager, scope=None):
        self.queries.append(query)
        return self.documents

    async def _aget_relevant_documents(self, query, *, run_manager, scope=None):
        return self._get_relevant_documents(query, run_manager=run_manager, scope=scope)


def passages(*texts: str, source: str = "handbook.md", section: str = "Leave") -> list[Document]:
    return [Document(t, metadata={"source": source, "section": section}) for t in texts]


WORKSPACE = UUID("0190a000-0000-7000-8000-000000000001")


def filled_store(settings, *paths: Path, workspace: UUID = WORKSPACE, llm=None) -> MemoryStore:
    """These files, indexed for real in one workspace of an in-memory store."""
    store, files = MemoryStore(), {str(n): path for n, path in enumerate(paths)}

    class Disk:
        def read(self, key: str, max_bytes: int) -> StoredFile:
            return StoredFile(files[Path(key).stem].read_bytes(), None)

    indexer = Indexer(store, Disk(), KeywordEmbeddings(), settings, llm)
    for n, path in files.items():
        source = store.add_source(workspace, path.name, storage_key=f"{workspace}/{n}{path.suffix}")
        assert indexer.index(workspace, source).status == "ready", path
    return store


def retriever_for(store: MemoryStore, k: int = 20) -> ScopedRetriever:
    return ScopedRetriever(store=store, embeddings=KeywordEmbeddings(), k=k)


# ---------------------------------------------------------------
# Errors from the model provider
# ---------------------------------------------------------------
def provider_error(code: int, status: str) -> Exception:
    """What a failed Gemini call raises, wrapped the way LangChain wraps it."""
    from google.genai.errors import ClientError, ServerError

    kind = ServerError if code >= 500 else ClientError
    cause = kind(code, {"error": {"code": code, "status": status, "message": status}})
    wrapped = RuntimeError("Error calling model")
    wrapped.__cause__ = cause
    return wrapped


# ---------------------------------------------------------------
# The whole flow
# ---------------------------------------------------------------
PERSONA = Persona("Ava", "Lumen Lamps")


def run_graph(graph, message: str, **state) -> tuple[dict, list[dict]]:
    """One message through the graph: (the final state, the events a website would stream)."""
    async def run():
        final, events = {}, []
        async for mode, data in graph.astream(
                {"message": message, "persona": PERSONA, **state},
                stream_mode=["custom", "values"]):
            if mode == "values":
                final = data
            else:
                events.append(data)
        return final, events

    return asyncio.run(run())
