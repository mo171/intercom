"""
Index one uploaded file, after the upload has been answered.

Two kinds of failure:

    permanent   a broken PDF, an unsupported file: trying again gives the same error
    transient   the model provider's rate limit, a network error, the database restarting:
                worth another try

The file is marked failed either way, with a reason a person can read, and the other files
carry on.
"""

import logging
import time
from pathlib import Path

from langchain_core.vectorstores import VectorStore

from app.ingestion.index import DocumentIndex, index_file
from app.observability import logs
from app.providers.errors import provider_problem

log = logging.getLogger("movinmind.workers")

def is_transient(error: BaseException) -> bool:
    """The error, or one it was raised from (`raise ... from`), is worth a retry."""
    return provider_problem(error) in ("rate_limited", "unavailable")


class Ingestor:
    """Everything one file needs: where to store it, what is stored, who to tell."""

    def __init__(self, vector_store: VectorStore, settings, jobs, index: DocumentIndex, llm=None):
        self.vector_store, self.settings, self.jobs = vector_store, settings, jobs
        self.index, self.llm = index, llm

    def run_file(self, job_id: str, n: int, path: Path, tenant: str, group: str) -> None:
        token = logs.request_id.set(job_id[:12])  # every log line of this file: the job id
        try:
            self._run(job_id, n, path, tenant, group)
        finally:
            logs.request_id.reset(token)

    def _run(self, job_id: str, n: int, path: Path, tenant: str, group: str) -> None:
        start = time.perf_counter()
        self.jobs.update(job_id, n, status="running", error=None)
        try:
            result = index_file(path, self.vector_store, self.settings, self.index, self.llm,
                                tenant=tenant, group=group)
        except Exception as error:
            log.exception("ingest %s failed", path.name)
            self.jobs.update(job_id, n, status="failed", error=(
                "The model or the database could not be reached." if is_transient(error)
                else "Could not read or store this file."))
            return
        seconds = round(time.perf_counter() - start, 2)
        self.jobs.update(job_id, n, status="done", chunks=result.chunks, action=result.action,
                         added=result.added, removed=result.removed, seconds=seconds)
        log.info("ingested %s: %s", path.name, result.action,
                 extra={"added": result.added, "removed": result.removed, "seconds": seconds})
