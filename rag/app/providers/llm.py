import time

from langchain_core.language_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import PrivateAttr

from app.config import Settings
from app.providers.errors import provider_problem

REST = 60.0  # seconds a model is left alone after "over your limit"


class RestingChat(ChatGoogleGenerativeAI):
    """A model that isn't asked again for a minute after it said it is over its limit.

    An answer takes three calls. Asking a model that will refuse all three costs the visitor a
    second for nothing, so meanwhile the refusal is repeated at once and a backup gets the call."""

    _until: float = PrivateAttr(0.0)
    _refusal: Exception | None = PrivateAttr(None)

    def _check(self) -> None:
        if self._refusal is not None and time.monotonic() < self._until:
            raise self._refusal

    def _remember(self, error: Exception) -> None:
        if provider_problem(error) == "rate_limited":
            self._until, self._refusal = time.monotonic() + REST, error

    async def _agenerate(self, *args, **kwargs):
        self._check()
        try:
            return await super()._agenerate(*args, **kwargs)
        except Exception as error:
            self._remember(error)
            raise

    async def _astream(self, *args, **kwargs):
        self._check()
        try:
            async for chunk in super()._astream(*args, **kwargs):
                yield chunk
        except Exception as error:
            self._remember(error)
            raise


def get_llm(settings: Settings, model: str | None = None, *, tries: int = 2,
            timeout: float | None = None) -> ChatGoogleGenerativeAI:
    """One chat model (`model`: another one than LLM_MODEL, e.g. VISION_MODEL)."""
    return RestingChat(
        model=model or settings.llm_model,
        temperature=settings.temperature,
        google_api_key=settings.gemini_api_key,
        max_retries=tries,  # 2: one more try after a network hiccup or an overload
        timeout=timeout or settings.llm_timeout_seconds,
        max_output_tokens=settings.max_answer_tokens or None,
    )


def get_chat_llm(settings: Settings) -> BaseChatModel:
    """The model that answers visitors, with others behind it.

    When LLM_MODEL is over its limit, slow or down, the first of BACKUP_MODELS takes that one call
    at once: a visitor is waiting. Each model has its own limits, so after the last one the first
    backup gets a second chance."""
    backups = [m.strip() for m in settings.backup_models.split(",")
               if m.strip() and m.strip() != settings.llm_model]
    if not backups:
        return get_llm(settings)
    first = get_llm(settings, tries=1, timeout=settings.first_model_timeout_seconds)
    return first.with_fallbacks([get_llm(settings, model, tries=1)
                                 for model in [*backups, backups[0]]])
