"""
Embeddings: text → vector, with Google's gemini-embedding-2.

Two things LangChain's own wrapper doesn't do for this model:

1. Say what the text is for. The model takes the task inside the text ("task: search
   result | query: ..."), not as a parameter. Questions and passages get different ones.
2. Pace the passages. Google counts every passage as one request, and the free tier allows
   100 a minute for passages and visitors' questions together. Passages wait their turn
   below that limit (EMBED_PASSAGES_PER_MINUTE), so an upload never uses up the questions'
   share. Questions never wait.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable

from google import genai
from google.genai import types
from langchain_core.embeddings import Embeddings

from app.config import Settings
from app.providers.errors import provider_problem

BATCH = 20  # passages per call
WINDOW = 60.0  # the provider counts per minute
RETRY_WAITS = (15.0, 45.0)  # passages only: seconds to wait after "too many requests"


class Pacer:
    """At most `per_minute` passages in any 60 seconds. 0 = no limit."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.per_minute, self.clock, self.sleep = per_minute, clock, sleep
        self._sent: deque[float] = deque()  # when each recent passage was sent
        self._lock = threading.Lock()

    def wait_for(self, count: int) -> None:
        """Return once `count` more passages may be sent, and book them."""
        if self.per_minute <= 0:
            return
        if count > self.per_minute:
            raise ValueError(f"{count} passages at once, but only {self.per_minute} a minute")
        while True:
            with self._lock:
                now = self.clock()
                while self._sent and now - self._sent[0] >= WINDOW:
                    self._sent.popleft()
                over = len(self._sent) + count - self.per_minute
                if over <= 0:
                    self._sent.extend([now] * count)
                    return
                pause = WINDOW - (now - self._sent[over - 1])
            self.sleep(max(pause, 0.01))  # not while holding the lock


def unit(vector: list[float]) -> list[float]:
    """Length 1, so every store compares angles only."""
    length = math.sqrt(sum(v * v for v in vector))
    if not length:
        raise ValueError("the embedding model returned an empty vector")
    return [v / length for v in vector]


class GeminiEmbeddings(Embeddings):
    def __init__(self, client: genai.Client, model: str, dimensions: int, pacer: Pacer):
        self.client, self.model = client, model
        self.dimensions, self.pacer = dimensions, pacer

    def _embed(self, texts: list[str]) -> list[list[float]]:
        result = self.client.models.embed_content(
            model=self.model,
            contents=[types.Content(parts=[types.Part(text=text)]) for text in texts],
            config=types.EmbedContentConfig(output_dimensionality=self.dimensions))
        vectors = [e.values or [] for e in result.embeddings or []]
        if len(vectors) != len(texts) or any(len(v) != self.dimensions for v in vectors):
            raise ValueError(f"asked for {len(texts)} vectors of {self.dimensions} numbers, got "
                             f"{[len(v) for v in vectors]}")
        return [unit(v) for v in vectors]

    def embed_query(self, text: str) -> list[float]:
        return self._embed([f"task: search result | query: {text}"])[0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        size = min(BATCH, self.pacer.per_minute) if self.pacer.per_minute > 0 else BATCH
        for start in range(0, len(texts), size):
            batch = [f"title: none | text: {text}" for text in texts[start:start + size]]
            vectors += self._embed_batch(batch)
        return vectors

    def _embed_batch(self, batch: list[str]) -> list[list[float]]:
        for pause in (*RETRY_WAITS, None):
            self.pacer.wait_for(len(batch))
            try:
                return self._embed(batch)
            except Exception as error:
                if pause is None or provider_problem(error) != "rate_limited":
                    raise
                self.pacer.sleep(pause)
        raise AssertionError("unreachable")


def get_embeddings(settings: Settings) -> Embeddings:
    """The embedding model used everywhere in MovinMind (text → vector)."""
    if settings.gemini_api_key is None:
        raise RuntimeError("GEMINI_API_KEY is not set: the embedding model needs it.")
    client = genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(timeout=int(settings.llm_timeout_seconds * 1000)))
    return GeminiEmbeddings(client, settings.embedding_model, settings.embedding_dimensions,
                            Pacer(settings.embed_passages_per_minute))
