from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from langchain_core.documents import Document

from app.store.scope import Scope


@dataclass(frozen=True)
class Claim:
    """A source this run is indexing. Only the latest claim may save its result."""

    source_id: UUID
    workspace_id: UUID
    revision: int
    kind: str  # "file" or "text"
    name: str  # the file name, or the title of a pasted text
    storage_key: str | None
    text: str | None
    group: str


@dataclass(frozen=True)
class Chunk:
    """One passage, ready to be stored."""

    content: str
    vector: str  # "[0.1,0.2,...]", as Postgres reads and writes it
    section: str | None = None
    page: int | None = None  # counted from 1
    content_type: str = "text"  # or "table", "image"
    flagged: str | None = None


class SourceStore(Protocol):
    def search(self, scope: Scope, question: str, vector: list[float],
               k: int) -> list[Document]:
        """The k best passages of the scope, by meaning and by keywords, best first."""

    def sample(self, scope: Scope, count: int) -> list[Document]:
        """Passages from the start of every source, for the suggested questions."""

    def claim(self, workspace_id: UUID, source_id: UUID) -> Claim | None:
        """Start indexing a source. None: there is no such source in this workspace."""

    def vectors_of(self, claim: Claim) -> dict[tuple[str | None, str], str]:
        """(section, content) → vector of the source's current passages, if they were
        embedded by today's model: an unchanged passage needn't be embedded again."""

    def complete(self, claim: Claim, chunks: list[Chunk], *, etag: str | None = None,
                 size: int | None = None, notes: tuple[str, ...] = ()) -> bool:
        """Swap the source's passages for these, all at once. False: a newer run claimed
        the source, or it was deleted, so nothing was saved."""

    def fail(self, claim: Claim, reason: str) -> bool:
        """Save why it failed. Passages from an earlier success keep answering."""

    def ping(self) -> None:
        """Raises when the store can't be reached."""
