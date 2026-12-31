"""
The vector database: a local Chroma folder, until the store moves to the shared Postgres
database. The tests use LangChain's in-memory store.

The app talks to it through LangChain's VectorStore interface. What that doesn't cover (list
or count what's stored, read every chunk back, empty the store) is at the bottom.
"""

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore, VectorStore

from app.config import ROOT, Settings


# ---------------------------------------------------------------
# One builder per database
# ---------------------------------------------------------------
def make_chroma(settings: Settings, embeddings: Embeddings) -> Chroma:
    """Chroma, saved to a folder so data survives restarts."""
    return Chroma(
        collection_name=settings.collection_name,
        embedding_function=embeddings,
        persist_directory=str(ROOT / settings.chroma_path),
        collection_metadata={"hnsw:space": "cosine"},  # compare vectors by angle
    )


def get_vector_store(settings: Settings, embeddings: Embeddings) -> VectorStore:
    """The vector database."""
    return make_chroma(settings, embeddings)


# ---------------------------------------------------------------
# What the common interface doesn't cover
# ---------------------------------------------------------------
def stored_metadatas(store: VectorStore) -> list[dict]:
    """The metadata of every stored chunk (used to list files and count chunks)."""
    if isinstance(store, Chroma):
        return [m or {} for m in store.get(include=["metadatas"])["metadatas"]]
    if isinstance(store, InMemoryVectorStore):
        return [record["metadata"] for record in store.store.values()]
    raise TypeError(f"Unsupported vector store: {type(store).__name__}")


def stored_documents(store: VectorStore) -> list[Document]:
    """Every stored chunk with its text and metadata (keyword search needs the text)."""
    if isinstance(store, Chroma):
        data = store.get(include=["documents", "metadatas"])
        return [Document(page_content=text, metadata=meta or {}, id=id_)
                for id_, text, meta in zip(data["ids"], data["documents"], data["metadatas"],
                                           strict=True)]
    if isinstance(store, InMemoryVectorStore):
        return [Document(page_content=r["text"], metadata=r["metadata"], id=r["id"])
                for r in store.store.values()]
    raise TypeError(f"Unsupported vector store: {type(store).__name__}")


def count_chunks(store: VectorStore) -> int:
    """How many chunks are stored, without reading them (cheap: asked before every search)."""
    if isinstance(store, Chroma):
        return store._collection.count()  # the underlying chromadb collection
    if isinstance(store, InMemoryVectorStore):
        return len(store.store)
    raise TypeError(f"Unsupported vector store: {type(store).__name__}")


def delete_chunks(store: VectorStore, filters: dict) -> None:
    """Section 11: delete only the chunks whose metadata matches, e.g. one tenant's.

    Done by the database itself, with the same translated filter a search uses."""
    from app.retrieval.filters import python_filter, to_native_filter  # (imports this file)

    native = to_native_filter(store, filters)
    if isinstance(store, Chroma):
        store._collection.delete(where=native)
    elif isinstance(store, InMemoryVectorStore):
        keep = python_filter(filters)
        for key in [k for k, r in store.store.items()
                    if keep(Document(page_content=r["text"], metadata=r["metadata"]))]:
            del store.store[key]
    else:
        raise TypeError(f"Unsupported vector store: {type(store).__name__}")


def clear_vector_store(store: VectorStore) -> None:
    """Delete every chunk, keeping an empty collection ready for new ones."""
    if isinstance(store, Chroma):
        store.reset_collection()
    elif isinstance(store, InMemoryVectorStore):
        store.store.clear()
    else:
        raise TypeError(f"Unsupported vector store: {type(store).__name__}")
