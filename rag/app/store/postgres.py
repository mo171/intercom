"""
The store: MovinDesk's Postgres database on Neon.

A search runs two searches in ONE round trip and merges their rankings:

    by meaning    the chunks whose vectors are closest to the question's
    by keywords   full-text search over the headings and the text ("MFA", "S1042")
    merged        Reciprocal Rank Fusion: score = Σ 1 / (60 + rank)

Two locks keep workspaces apart. Every statement below names its workspace. And every
request first tells the database which workspace it is for (NAME_WORKSPACE): Neon's row rules then
hide every other workspace's rows from this service, so a statement that forgot its filter
would find nothing.

The vector search is exact, not approximate: it first takes the
workspace's chunks, then ranks them.
"""

from uuid import UUID

import certifi
from langchain_core.documents import Document
from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.store.scope import Scope
from app.store.types import Chunk, Claim

RRF_K = 60  # the usual value: a first place shouldn't outweigh several good ones

SEARCH = """
WITH mine AS MATERIALIZED (
  SELECT c.id, c.embedding
  FROM chunks c JOIN sources s ON s.id = c.source_id
  WHERE c.workspace_id = %(workspace)s AND c.access_group = ANY(%(groups)s)
    AND split_part(s.index_version, '/', 1) = %(model)s
), by_meaning AS (
  SELECT id, 1 - (embedding <=> %(vector)s::vector) AS similarity,
    row_number() OVER (ORDER BY embedding <=> %(vector)s::vector, id) AS rank
  FROM mine ORDER BY rank LIMIT %(k)s
), asked AS (
  -- Any of the question's words, not all of them.
  SELECT replace(plainto_tsquery('english', %(question)s)::text, ' & ', ' | ')::tsquery AS words
), by_keywords AS (
  SELECT c.id, row_number() OVER (ORDER BY ts_rank(c.search, asked.words, 1) DESC, c.id) AS rank
  FROM asked, chunks c JOIN sources s ON s.id = c.source_id
  WHERE c.workspace_id = %(workspace)s AND c.access_group = ANY(%(groups)s)
    AND split_part(s.index_version, '/', 1) = %(model)s AND c.search @@ asked.words
  ORDER BY rank LIMIT %(k)s
), best AS (
  SELECT id, sum(1.0 / (%(rrf)s + rank)) AS score, max(similarity) AS similarity
  FROM (SELECT id, rank, similarity FROM by_meaning
        UNION ALL SELECT id, rank, NULL FROM by_keywords) ranked
  GROUP BY id ORDER BY score DESC, id LIMIT %(k)s
)
SELECT c.id, c.source_id, s.name, c.content, c.section, c.page, c.content_type, c.flagged,
  best.similarity::float8, best.score::float8
FROM best JOIN chunks c ON c.id = best.id JOIN sources s ON s.id = c.source_id
ORDER BY best.score DESC, c.id
"""

# The next revision is claimed before the content is read, so the run that claims last always
# reads the newest content, and only it may save (packages/db/src/sources.ts does the same).
CLAIM = """
UPDATE sources SET revision = revision + 1, status = 'processing', error = NULL,
  updated_at = GREATEST(clock_timestamp(), updated_at + interval '1 microsecond')
WHERE id = %s AND workspace_id = %s
RETURNING id, workspace_id, revision, kind, name, storage_key, text, access_group
"""

COMPLETE = """
UPDATE sources SET status = 'ready', error = NULL, size = COALESCE(%(size)s, size),
  chunk_count = %(count)s, ingested_etag = %(etag)s, index_version = %(version)s,
  notes = %(notes)s,
  updated_at = GREATEST(clock_timestamp(), updated_at + interval '1 microsecond')
WHERE id = %(source)s AND workspace_id = %(workspace)s AND revision = %(revision)s
RETURNING id
"""

FAIL = """
UPDATE sources SET status = CASE WHEN chunk_count > 0 THEN 'ready' ELSE 'failed' END,
  error = %(reason)s, ingested_etag = CASE WHEN chunk_count > 0 THEN ingested_etag END,
  updated_at = GREATEST(clock_timestamp(), updated_at + interval '1 microsecond')
WHERE id = %(source)s AND workspace_id = %(workspace)s AND revision = %(revision)s
RETURNING id
"""

# The first passage of every source, then the second of every source...
SAMPLE = """
SELECT c.id, c.source_id, s.name, c.content, c.section, c.page, c.content_type, c.flagged,
  NULL::float AS similarity, 0::float AS score
FROM chunks c JOIN sources s ON s.id = c.source_id
WHERE c.workspace_id = %(workspace)s AND c.access_group = ANY(%(groups)s) AND c.flagged IS NULL
ORDER BY c.position, s.created_at LIMIT %(count)s
"""

NAME_WORKSPACE = "SELECT set_config('app.workspace_id', %s, true)"  # true: this transaction

VECTORS = """
SELECT c.section, c.content, c.embedding::text AS vector
FROM chunks c JOIN sources s ON s.id = c.source_id
WHERE c.source_id = %s AND c.workspace_id = %s AND split_part(s.index_version, '/', 1) = %s
"""

INSERT = """
INSERT INTO chunks (id, workspace_id, source_id, position, content, token_count, embedding,
  section, page, content_type, access_group, flagged)
VALUES (uuidv7(), %s, %s, %s, %s, %s, %s::vector, %s, %s, %s, %s, %s)
"""


def vector_text(vector: list[float]) -> str:
    """A vector the way Postgres reads it."""
    return "[" + ",".join(map(repr, vector)) + "]"


def tokens(text: str) -> int:
    return max(1, round(len(text) / 4))  # an estimate: about 4 characters per token


def make_pool(url: str) -> ConnectionPool:
    """A few connections, kept open: opening one takes several round trips."""
    return ConnectionPool(
        url, min_size=1, max_size=5, timeout=10, open=True,
        check=ConnectionPool.check_connection,  # Neon may have slept since the last use
        # autocommit: each batch, or each transaction() block, is its own transaction.
        kwargs={"autocommit": True, "row_factory": dict_row, "connect_timeout": 10,
                "sslmode": "verify-full", "sslrootcert": certifi.where(),
                # Neon's pooler shares server connections between clients
                "prepare_threshold": None})


class PostgresStore:
    def __init__(self, pool: ConnectionPool, *, model: str, version: str):
        """model: whose vectors these are. version: model + chunk settings, saved with
        every source, so a later change of settings shows what to index again."""
        self.pool, self.model, self.version = pool, model, version

    def _ask(self, workspace_id: UUID, statement: str, params) -> list[dict]:
        """One statement that can see this workspace and no other.

        Both lines go to the database as one batch (a pipeline), which Postgres runs as one
        transaction: the setting is gone when it ends, so the next user of the connection
        starts with nothing."""
        with self.pool.connection() as db:
            with db.pipeline():
                db.execute(NAME_WORKSPACE, (str(workspace_id),))
                cursor = db.execute(statement, params)
            return cursor.fetchall()

    # ---- questions ----
    def search(self, scope: Scope, question: str, vector: list[float],
               k: int) -> list[Document]:
        rows = self._ask(scope.workspace_id, SEARCH, {
            "workspace": scope.workspace_id, "groups": list(scope.groups),
            "model": self.model, "vector": vector_text(vector), "question": question,
            "k": k, "rrf": RRF_K})
        return [to_document(row) for row in rows]

    def sample(self, scope: Scope, count: int) -> list[Document]:
        rows = self._ask(scope.workspace_id, SAMPLE, {
            "workspace": scope.workspace_id, "groups": list(scope.groups), "count": count})
        return [to_document(row) for row in rows]

    # ---- indexing ----
    def claim(self, workspace_id: UUID, source_id: UUID) -> Claim | None:
        rows = self._ask(workspace_id, CLAIM, (source_id, workspace_id))
        if not rows:
            return None
        row = rows[0]
        return Claim(
            source_id=row["id"], workspace_id=row["workspace_id"], revision=row["revision"],
            kind=row["kind"], name=row["name"], storage_key=row["storage_key"],
            text=row["text"], group=row["access_group"])

    def vectors_of(self, claim: Claim) -> dict[tuple[str | None, str], str]:
        rows = self._ask(claim.workspace_id, VECTORS,
                         (claim.source_id, claim.workspace_id, self.model))
        return {(row["section"], row["content"]): row["vector"] for row in rows}

    def complete(self, claim: Claim, chunks: list[Chunk], *, etag: str | None = None,
                 size: int | None = None, notes: tuple[str, ...] = ()) -> bool:
        with self.pool.connection() as db, db.transaction():  # all of it, or none of it
            db.execute(NAME_WORKSPACE, (str(claim.workspace_id),))
            saved = db.execute(COMPLETE, {
                **self._key(claim), "size": size, "count": len(chunks), "etag": etag,
                "version": self.version, "notes": list(notes)}).fetchone()
            if saved is None:
                return False
            self._delete_chunks(db, claim)
            with db.cursor() as cursor:
                cursor.executemany(INSERT, [
                    (claim.workspace_id, claim.source_id, n, c.content, tokens(c.content),
                     c.vector, c.section, c.page, c.content_type, claim.group, c.flagged)
                    for n, c in enumerate(chunks)])
            return True

    def fail(self, claim: Claim, reason: str) -> bool:
        return bool(self._ask(claim.workspace_id, FAIL, {**self._key(claim), "reason": reason}))

    def ping(self) -> None:
        with self.pool.connection() as db:
            db.execute("SELECT 1 FROM chunks LIMIT 1")

    def close(self) -> None:
        self.pool.close()

    @staticmethod
    def _key(claim: Claim) -> dict:
        return {"source": claim.source_id, "workspace": claim.workspace_id,
                "revision": claim.revision}

    @staticmethod
    def _delete_chunks(db: Connection, claim: Claim) -> None:
        db.execute("DELETE FROM chunks WHERE source_id = %s AND workspace_id = %s",
                   (claim.source_id, claim.workspace_id))


def to_document(row: dict) -> Document:
    """A row → the passage the graph works with. `source_label` counts pages from 0."""
    metadata = {"source": row["name"], "source_id": str(row["source_id"]),
                "section": row["section"], "content_type": row["content_type"],
                "similarity": row["similarity"], "fusion_score": round(row["score"], 4)}
    if row["page"] is not None:
        metadata["page"] = row["page"] - 1
    if row["flagged"]:
        metadata["suspicious"] = row["flagged"]
    return Document(id=str(row["id"]), page_content=row["content"], metadata=metadata)
