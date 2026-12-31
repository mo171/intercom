"""
POST /v1/ingest   index one source: a file already in the bucket, or a pasted text.

The website creates the source and stores the file; this reads it, and answers when the
work is DONE, not before: Cloud Run pauses a server between requests, so work left for later
might never finish. The source's row says how it went, and so does the answer.
"""

from fastapi import APIRouter

from app.api.deps import IngestPass, ServicesDep
from app.api.schemas import IngestRequest, IngestResult

router = APIRouter(tags=["ingest"])


@router.post("/v1/ingest", response_model=IngestResult)
def ingest(body: IngestRequest, services: ServicesDep, caller: IngestPass) -> IngestResult:
    """Index a source of the pass's workspace. Another workspace's source answers 404."""
    return services.ingest.index(body.source_id, caller.scope)
