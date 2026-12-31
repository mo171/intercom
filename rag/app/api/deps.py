"""What a route needs, handed to it by FastAPI: the services, and the caller's pass.

The services are built once, when the server starts (main.py), and kept on app.state."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.errors import ApiError
from app.api.services import Services
from app.auth import InvalidPass, Pass, Purpose
from app.observability import logs

bearer = HTTPBearer(auto_error=False)  # Authorization: Bearer <pass>


def get_services(request: Request) -> Services:
    return request.app.state.services


ServicesDep = Annotated[Services, Depends(get_services)]


def pass_for(purpose: Purpose) -> Callable[..., Pass]:
    """The caller's pass, if it is valid and made for this purpose."""

    def check(services: ServicesDep, sent: Annotated[
            HTTPAuthorizationCredentials | None, Depends(bearer)]) -> Pass:
        if sent is None:
            raise ApiError(401, "no_pass", "Send a pass: Authorization: Bearer <pass>.")
        try:
            found = services.passes.read(sent.credentials)
        except InvalidPass as error:
            # The reason is for our log. The caller only learns that it wasn't accepted.
            logs.api.warning("pass refused", extra={"reason": str(error)})
            raise ApiError(401, "invalid_pass", "This pass is not valid.") from None
        if found.purpose != purpose:
            raise ApiError(403, "wrong_purpose", f"This pass is not for {purpose!r}.")
        return found

    return check


AnswerPass = Annotated[Pass, Depends(pass_for("answer"))]
SuggestPass = Annotated[Pass, Depends(pass_for("suggest"))]
IngestPass = Annotated[Pass, Depends(pass_for("ingest"))]
