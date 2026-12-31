"""
POST /v1/ingest   index one source: a file already in the bucket, or a pasted text.

The website creates the source and stores the file; this reads it, and answers when the
work is DONE, not before: Cloud Run pauses a server between requests, so work left for later
might never finish. The source's row says how it went, and so does the answer.
"""

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.deps import IngestPass, ServicesDep
from app.api.schemas import IngestRequest, IngestResult, QuestionsOut
from app.ingestion.indexer import BUSY
from app.observability import logs

router = APIRouter(tags=["ingest"])


HEARTBEAT = 15.0  # seconds. Callers and proxies give up on a connection that stays silent


@router.post("/v1/ingest", response_model=IngestResult)
async def ingest(body: IngestRequest, services: ServicesDep, caller: IngestPass):
    """Index a source of the pass's workspace. Another workspace's source answers 404.

    A long file takes minutes. After the first 15 seconds the answer starts, and a space goes out
    now and then until the result is there: JSON allows spaces before it."""
    work = asyncio.create_task(asyncio.to_thread(
        services.ingest.index, body.source_id, caller.scope, body.will_retry))
    done, _ = await asyncio.wait({work}, timeout=HEARTBEAT)
    if done:
        return work.result()

    async def slowly() -> AsyncIterator[str]:
        while not work.done():
            yield " "
            await asyncio.wait({work}, timeout=HEARTBEAT)
        try:
            yield work.result().model_dump_json()
        except Exception:  # noqa: BLE001 - the 200 is already sent, so the failure is the result
            logs.api.exception("indexing %s failed", body.source_id)
            yield IngestResult(status="failed", error=BUSY, retry=True).model_dump_json()

    return StreamingResponse(slowly(), media_type="application/json")


@router.post("/v1/suggested-questions", response_model=QuestionsOut)
async def suggested_questions(services: ServicesDep, caller: IngestPass) -> QuestionsOut:
    """Up to four questions the workspace's documents answer. None without documents."""
    return QuestionsOut(questions=await services.questions.suggest(caller.scope))
