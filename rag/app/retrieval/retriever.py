import asyncio

from langchain_core.callbacks import (
    AsyncCallbackManagerForRetrieverRun,
    CallbackManagerForRetrieverRun,
)
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.retrievers import BaseRetriever
from pydantic import ConfigDict

from app.store.scope import Scope


class ScopedRetriever(BaseRetriever):
    """Searches one scope: retriever.invoke("question", scope=scope).

    Without a scope it raises. A code path that forgets it fails, instead of searching
    every workspace."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    store: object  # a SourceStore (a Protocol, which pydantic can't check)
    embeddings: Embeddings
    k: int = 20

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun,
        scope: Scope | None = None,
    ) -> list[Document]:
        if not isinstance(scope, Scope):
            raise PermissionError("search refused: no scope")
        return self.store.search(scope, query, self.embeddings.embed_query(query), self.k)

    async def _aget_relevant_documents(
        self, query: str, *, run_manager: AsyncCallbackManagerForRetrieverRun,
        scope: Scope | None = None,
    ) -> list[Document]:
        # The database and embedding clients block, so they wait in a thread
        return await asyncio.to_thread(self._get_relevant_documents, query,
                                       run_manager=run_manager.get_sync(), scope=scope)
