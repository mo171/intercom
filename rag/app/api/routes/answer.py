"""
POST /v1/answer: one visitor message in, a stream of Server-Sent Events out.

SSE is plain text over a normal HTTP response that stays open. The events, in order:

    decision  {"outcome": "answered", "reason": null}
    text      {"text": "You have 30 days "}      a finished, checked piece of the reply
    done      {AnswerDone}                       how it ended: this is the event to save

    error     {"code": ..., "message": ...}      instead of done: something failed

`done` has the last word. An answer can still be handed off after some text was sent, when a
later sentence fails its check: then `done` says "handoff", and the text must be taken back.
Without `done` (an error, or a broken connection) the visitor goes to a person too.

When the website hangs up, because a team member took over, the work stops: model calls included.
"""

import json
from collections.abc import AsyncIterator
from contextlib import aclosing

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.api.deps import AnswerPass, ServicesDep, SuggestPass
from app.api.errors import error_body, to_api_error
from app.api.schemas import AnswerRequest, SuggestRequest
from app.auth import Pass
from app.observability import logs

router = APIRouter(tags=["answer"])


def sse(event: str, data: dict) -> str:
    """One Server-Sent Event, as text."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def streamed(pieces: AsyncIterator[tuple[str, dict]], caller: Pass,
             request: Request) -> StreamingResponse:
    async def events() -> AsyncIterator[str]:
        try:
            async with aclosing(pieces) as stream:
                async for event, data in stream:
                    yield sse(event, data)
        except Exception as exc:
            # The 200 status and headers are already sent: the error travels as an event.
            error = to_api_error(exc)
            if error.status >= 500:
                logs.api.error("request %s failed", caller.request_id, exc_info=exc)
            yield sse("error", error_body(error, request)["error"])

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})  # proxies: don't buffer


SSE = {200: {"content": {"text/event-stream": {}}, "description": "Server-Sent Events"}}


@router.post("/v1/answer", response_class=StreamingResponse, responses=SSE)
async def answer(body: AnswerRequest, services: ServicesDep, caller: AnswerPass,
                 request: Request) -> StreamingResponse:
    return streamed(services.answers.stream(body, caller), caller, request)


@router.post("/v1/suggest", response_class=StreamingResponse, responses=SSE)
async def suggest(body: SuggestRequest, services: ServicesDep, caller: SuggestPass,
                  request: Request) -> StreamingResponse:
    """A draft for a team member: `text` events, then `done` (or `error`)."""
    return streamed(services.answers.draft(body, caller), caller, request)
