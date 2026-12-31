"""
Metadata filters: search only part of the knowledge base.

The app describes a filter in ONE simple, database-neutral form:

    {"source": "northwind_offices.csv"}               source == "northwind_offices.csv"
    {"file_type": ["pdf", "docx"]}                     file_type is pdf OR docx
    {"file_type": "md", "section": "Leave Policy"}     both must match (AND)

Every database has its own filter language, so we translate in ONE place:

    Chroma     {"$and": [{"file_type": {"$in": ["pdf", "docx"]}}, ...]}
    In-memory  a Python function: Document → True / False   (used in tests)
"""

from collections.abc import Callable

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore, VectorStore

Value = str | int | bool
Filters = dict[str, Value | list[Value]]


def chroma_filter(filters: Filters) -> dict:
    clauses = [{key: {"$in": value}} if isinstance(value, list) else {key: value}
               for key, value in filters.items()]
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


def python_filter(filters: Filters) -> Callable[[Document], bool]:
    def matches(doc: Document) -> bool:
        return all(
            doc.metadata.get(key) in value if isinstance(value, list)
            else doc.metadata.get(key) == value
            for key, value in filters.items()
        )

    return matches


def to_native_filter(store: VectorStore, filters: Filters | None):
    """Translate the neutral filter into `store`'s own filter language (None = no filter)."""
    if not filters:
        return None
    if isinstance(store, Chroma):
        return chroma_filter(filters)
    if isinstance(store, InMemoryVectorStore):
        return python_filter(filters)
    raise TypeError(f"Filtering is not supported for {type(store).__name__}")
