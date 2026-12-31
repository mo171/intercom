"""
Where the knowledge lives: the `chunks` and `sources` tables of MovinDesk's own database.

    scope.py      whose knowledge may be searched: a workspace, and groups inside it
    postgres.py   the real store. All the SQL of this service is there
    memory.py     the same rules in memory, for the tests and the evaluations
    files.py      the uploaded files, in MovinDesk's bucket

The website owns these tables and their migrations (packages/db). This service signs in as
`rag_service`, which can use these two tables and nothing else.
"""

from app.store.scope import Scope
from app.store.types import Chunk, Claim, SourceStore

__all__ = ["Chunk", "Claim", "Scope", "SourceStore"]
