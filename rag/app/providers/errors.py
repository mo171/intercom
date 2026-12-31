"""
What went wrong with the model provider, in our own words.

Google's client, LangChain's wrapper around it and the HTTP library each raise their own
exceptions. The API (app/api/errors.py) and the ingestion workers (app/workers/tasks.py)
only need to know which of these happened:

    rate_limited   over the quota: the same call may work later
    auth           the key is missing, wrong or not allowed
    unavailable    the provider is down, overloaded or can't be reached
"""

from collections.abc import Iterator
from typing import Literal

import httpx
from google.genai.errors import APIError

ProviderProblem = Literal["rate_limited", "auth", "unavailable"]

# google-genai ships its own copy of httpx, so its network errors are another class.
TRANSPORT: tuple[type[BaseException], ...] = (httpx.TransportError, ConnectionError, TimeoutError)
try:
    import httpx2

    TRANSPORT += (httpx2.TransportError,)
except ImportError:
    pass


def causes(error: BaseException | None) -> Iterator[BaseException]:
    """The error, then the ones it was raised from: LangChain wraps Google's."""
    seen: set[int] = set()
    while error is not None and id(error) not in seen:
        yield error
        seen.add(id(error))
        error = error.__cause__ or error.__context__


def provider_problem(error: BaseException) -> ProviderProblem | None:
    """Which provider problem this is, or None when it is something else (our own bug)."""
    for cause in causes(error):
        if isinstance(cause, APIError):
            if cause.code == 429:
                return "rate_limited"
            # A wrong key is a 400 with this reason, not a 401.
            if cause.code in (401, 403) or "API_KEY_INVALID" in str(cause):
                return "auth"
            return "unavailable" if cause.code >= 500 else None
        if isinstance(cause, TRANSPORT):
            return "unavailable"
    return None
