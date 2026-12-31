"""
Index one source: read it, cut it into passages, embed them, and swap them in.

    claim → read → split → scan → embed → save (all at once)

The old passages keep answering until the new ones are saved, and they are replaced in the
same transaction: nobody can find the old text of an edited document. A newer upload wins
over a slower, older run. A failure is saved with a reason the owner can read.
"""

import logging
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from app.config import Settings
from app.ingestion.loaders import SUPPORTED
from app.ingestion.pipeline import chunk_text, prepare
from app.providers.errors import provider_problem
from app.store.files import FileMissing, Files, FileTooLarge
from app.store.postgres import vector_text
from app.store.types import Chunk, Claim, SourceStore

log = logging.getLogger("movinmind.indexer")

NO_TEXT = "No text could be found in this source."
UNREADABLE = "This file couldn't be read. It may be damaged or password-protected."
UNSUPPORTED = "This file type isn't supported."
MISSING = "The file couldn't be found. Upload it again."
BUSY = "We couldn't process this source right now. Try again in a minute."


class SourceNotFound(Exception):
    """There is no such source in this workspace."""


class Unusable(Exception):
    """The source itself is the problem: trying again gives the same result."""


@dataclass(frozen=True)
class Indexed:
    status: str  # "ready", "failed", or "replaced" (a newer run or a delete won)
    chunks: int = 0
    embedded: int = 0  # passages that were new: the others kept their vectors
    error: str | None = None
    retry: bool = False  # the same request may work later


class Indexer:
    def __init__(self, store: SourceStore, files: Files, embeddings: Embeddings,
                 settings: Settings, llm: BaseChatModel | None = None):
        self.store, self.files, self.embeddings = store, files, embeddings
        self.settings, self.llm = settings, llm

    def index(self, workspace_id: UUID, source_id: UUID) -> Indexed:
        claim = self.store.claim(workspace_id, source_id)
        if claim is None:
            raise SourceNotFound(source_id)
        try:
            return self._index(claim)
        except Unusable as error:
            return self._failed(claim, str(error))
        except Exception as error:  # the provider, the bucket or the database: say so, and why
            log.exception("indexing source %s failed", source_id,
                          extra={"problem": provider_problem(error) or type(error).__name__})
            return self._failed(claim, BUSY, retry=True)

    def _failed(self, claim: Claim, reason: str, retry: bool = False) -> Indexed:
        saved = self.store.fail(claim, reason)
        return Indexed("failed" if saved else "replaced", error=reason if saved else None,
                       retry=retry and saved)

    def _index(self, claim: Claim) -> Indexed:
        passages, etag, size = self._passages(claim)
        if not passages:
            raise Unusable(NO_TEXT)
        known = self.store.vectors_of(claim)
        keys = [(p.metadata.get("section"), p.page_content) for p in passages]
        new = [key for key in dict.fromkeys(keys) if key not in known]
        if new:
            vectors = self.embeddings.embed_documents([chunk_text(*key) for key in new])
            known |= {key: vector_text(v) for key, v in zip(new, vectors, strict=True)}
        chunks = [to_chunk(p, known[key]) for p, key in zip(passages, keys, strict=True)]
        if not self.store.complete(claim, chunks, etag=etag, size=size):
            return Indexed("replaced")
        log.info("indexed", extra={"source": str(claim.source_id), "chunks": len(chunks),
                                   "embedded": len(new)})
        return Indexed("ready", chunks=len(chunks), embedded=len(new))

    def _passages(self, claim: Claim) -> tuple[list[Document], str | None, int | None]:
        """The source's passages, and the ETag and size of its file."""
        if claim.kind == "text":
            title, text = claim.name.strip(), (claim.text or "").strip()
            if not text:
                raise Unusable(NO_TEXT)
            # The title is a heading, so "Opening hours" helps find "9 to 5, Monday to Friday"
            return self._read("text.md", f"# {title}\n\n{text}".encode()), None, None
        suffix = Path(claim.storage_key or "").suffix.lower()
        if suffix not in SUPPORTED:
            raise Unusable(UNSUPPORTED)
        limit = self.settings.max_source_mb * 1024 * 1024
        try:
            file = self.files.read(claim.storage_key, limit)
        except FileMissing:
            raise Unusable(MISSING) from None
        except FileTooLarge:
            raise Unusable(f"This file is larger than {self.settings.max_source_mb} MB. "
                           "Upload a smaller file.") from None
        return self._read(safe_name(claim.name, suffix), file.content), file.etag, \
            len(file.content)

    def _read(self, name: str, content: bytes) -> list[Document]:
        with tempfile.TemporaryDirectory() as folder:  # the loaders read from a path
            path = Path(folder) / name
            path.write_bytes(content)
            try:
                return prepare(path, self.settings, self.llm)
            except Exception as error:
                if provider_problem(error):  # describing a picture failed, not the file
                    raise
                log.warning("unreadable file", exc_info=True)
                raise Unusable(UNREADABLE) from error


def safe_name(name: str, suffix: str) -> str:
    """A file name for our own temporary folder. The name helps describe its pictures."""
    return re.sub(r"[^\w .-]", "_", Path(name).stem)[:80].strip(" .") + suffix


def to_chunk(passage: Document, vector: str) -> Chunk:
    meta = passage.metadata
    page = meta.get("page")  # the loaders count from 0
    return Chunk(content=passage.page_content, vector=vector, section=meta.get("section"),
                 page=page + 1 if isinstance(page, int) else None,
                 content_type=meta.get("content_type", "text"), flagged=meta.get("suspicious"))
