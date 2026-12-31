"""From a file to its passages: load → split → add context → screen."""

import hashlib
import json
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel

from app.config import Settings
from app.guardrails.documents import screen_chunks
from app.ingestion import sandbox
from app.ingestion.chunker import split_documents
from app.ingestion.contextual import add_headers, add_llm_context
from app.ingestion.loaders import load_path, parse
from app.ingestion.options import LoadOptions

# Every setting that changes the passages. Change one: the sources need indexing again.
CHUNK_SETTINGS = ("chunk_strategy", "chunk_size", "chunk_overlap", "contextual_chunks",
                  "pdf_parser", "image_descriptions", "scan_documents", "max_pages",
                  "max_table_rows", "max_pictures", "max_passages")
READERS = "2"  # raise it when the readers write a file down differently


def model_version(settings: Settings) -> str:
    """Whose vectors these are: only vectors of the same model may be compared."""
    return f"{settings.embedding_model}@{settings.embedding_dimensions}"


def index_version(settings: Settings) -> str:
    """The model and the chunk settings, saved with each source it was indexed with."""
    values = {name: str(getattr(settings, name)) for name in CHUNK_SETTINGS} | {
        "readers": READERS}
    digest = hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()
    return f"{model_version(settings)}/{digest[:12]}"


def chunk_text(section: str | None, content: str) -> str:
    """What is embedded: the headings above a passage say what it is about."""
    return f"{section}\n{content}" if section else content


def load_options(settings: Settings, llm: BaseChatModel | None = None,
                 describe_images: bool = True, note=lambda text: None) -> LoadOptions:
    """The settings → how files are read."""
    limits = {"max_pages": settings.max_pages, "max_rows": settings.max_table_rows,
              "max_pictures": settings.max_pictures, "note": note}
    if not describe_images or settings.image_descriptions == "off":
        return LoadOptions(settings.pdf_parser, None, **limits)
    from app.generation.generator import describe_image
    from app.providers.llm import get_llm

    # VISION_MODEL set: that model. Otherwise the LLM we were given (tests: a fake).
    vision = None if settings.vision_model else llm

    def describe(image: bytes, mime: str, context: str) -> str:
        nonlocal vision
        if vision is None:  # made at the first image: no images, no model needed
            vision = get_llm(settings, settings.vision_model or None)
        return describe_image(vision, image, mime, context)

    return LoadOptions(settings.pdf_parser, describe, **limits)


def chunk_path(path: str | Path, settings: Settings) -> list[Document]:
    """Load and split only: free, because pictures are not described here."""
    documents = load_path(path, load_options(settings, describe_images=False))
    return split_documents(
        documents, settings.chunk_size, settings.chunk_overlap, settings.chunk_strategy
    )


def add_context(chunks: list[Document], documents: list[Document], settings: Settings,
                llm: BaseChatModel | None = None) -> list[Document]:
    """Prefix each chunk with its context line, as CONTEXTUAL_CHUNKS says."""
    if settings.contextual_chunks == "headers":
        return add_headers(chunks)
    if settings.contextual_chunks == "llm":
        if llm is None:
            from app.providers.llm import get_llm

            llm = get_llm(settings)
        return add_llm_context(chunks, documents, llm, settings.max_concurrency)
    return chunks


def prepare(path: str | Path, settings: Settings, llm: BaseChatModel | None = None,
            note=lambda text: None) -> list[Document]:
    """Everything at `path` as passages, ready to be embedded. `note` is told what was left out.

    Documents are untrusted: every passage is cleaned of hidden characters, and the ones
    that give the model instructions are flagged (or dropped) before any prompt."""
    read = sandbox.reader(settings) if settings.isolate_parsing else parse
    documents = load_path(path, load_options(settings, llm, note=note), read)
    chunks = split_documents(
        documents, settings.chunk_size, settings.chunk_overlap, settings.chunk_strategy
    )
    chunks = screen_chunks(add_context(chunks, documents, settings, llm),
                           settings.scan_documents)
    chunks = [chunk for chunk in chunks if chunk.page_content.strip()]
    if len(chunks) > settings.max_passages:
        note(f"This source is too long: only its first {settings.max_passages:,} passages "
             "can be used. Split it into smaller files.")
    return chunks[:settings.max_passages]
