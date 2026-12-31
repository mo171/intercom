"""The store's rules in memory: what the tests and the evaluations use. It ranks keywords a
little differently from Postgres; tests/db checks the real one."""

import json
import math
from dataclasses import dataclass, field, replace
from itertools import zip_longest
from uuid import UUID, uuid4

from langchain_core.documents import Document

from app.retrieval.keywords import BM25, reciprocal_rank_fusion
from app.store.postgres import to_document, vector_text
from app.store.scope import EVERYONE, Scope
from app.store.types import Chunk, Claim


@dataclass
class Row:
    workspace_id: UUID
    name: str
    kind: str = "file"
    storage_key: str | None = None
    text: str | None = None
    group: str = EVERYONE
    status: str = "uploaded"
    error: str | None = None
    revision: int = 0
    notes: tuple[str, ...] = ()
    etag: str | None = None
    chunks: list[Document] = field(default_factory=list)
    vectors: list[str] = field(default_factory=list)


def cosine(a: list[float], b: list[float]) -> float:
    size = math.hypot(*a) * math.hypot(*b)
    return sum(x * y for x, y in zip(a, b, strict=True)) / size if size else 0.0


class MemoryStore:
    def __init__(self):
        self.sources: dict[UUID, Row] = {}

    def add_source(self, workspace_id: UUID, name: str, **fields) -> UUID:
        """What the website does when someone uploads a file or pastes a text."""
        source_id = uuid4()
        self.sources[source_id] = Row(workspace_id, name, **fields)
        return source_id

    def search(self, scope: Scope, question: str, vector: list[float],
               k: int) -> list[Document]:
        mine = [(doc, json.loads(v)) for row in self.sources.values()
                if row.workspace_id == scope.workspace_id and row.group in scope.groups
                for doc, v in zip(row.chunks, row.vectors, strict=True)]
        near = sorted(mine, key=lambda pair: -cosine(vector, pair[1]))
        by_meaning = [doc for doc, _ in near[:k]]
        by_keywords = BM25([doc for doc, _ in mine]).search(question, k)
        return reciprocal_rank_fusion([by_meaning, by_keywords])[:k]

    def sample(self, scope: Scope, count: int) -> list[Document]:
        mine = [row.chunks for row in self.sources.values()
                if row.workspace_id == scope.workspace_id and row.group in scope.groups]
        return [d for row in zip_longest(*mine) for d in row
                if d is not None and not d.metadata.get("suspicious")][:count]

    def claim(self, workspace_id: UUID, source_id: UUID) -> Claim | None:
        row = self.sources.get(source_id)
        if row is None or row.workspace_id != workspace_id:
            return None
        self.sources[source_id] = row = replace(row, revision=row.revision + 1,
                                                status="processing", error=None)
        return Claim(source_id, workspace_id, row.revision, row.kind, row.name,
                     row.storage_key, row.text, row.group)

    def _current(self, claim: Claim) -> Row | None:
        row = self.sources.get(claim.source_id)
        return row if row is not None and row.revision == claim.revision else None

    def vectors_of(self, claim: Claim) -> dict[tuple[str | None, str], str]:
        row = self.sources[claim.source_id]
        return {(d.metadata["section"], d.page_content): v
                for d, v in zip(row.chunks, row.vectors, strict=True)}

    def complete(self, claim: Claim, chunks: list[Chunk], *, etag: str | None = None,
                 size: int | None = None, notes: tuple[str, ...] = ()) -> bool:
        row = self._current(claim)
        if row is None:
            return False
        row.status, row.error, row.etag, row.notes = "ready", None, etag, notes
        row.chunks = [to_document({
            "id": uuid4(), "source_id": claim.source_id, "name": row.name,
            "content": c.content, "section": c.section, "page": c.page,
            "content_type": c.content_type, "flagged": c.flagged, "similarity": None,
            "score": 0}) for c in chunks]
        row.vectors = [c.vector for c in chunks]
        return True

    def fail(self, claim: Claim, reason: str) -> bool:
        row = self._current(claim)
        if row is None:
            return False
        row.status, row.error = ("ready" if row.chunks else "failed"), reason
        return True

    def ping(self) -> None:
        pass


__all__ = ["MemoryStore", "vector_text"]
