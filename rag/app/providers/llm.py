from langchain_google_genai import ChatGoogleGenerativeAI

from app.config import Settings


def get_llm(settings: Settings, model: str | None = None) -> ChatGoogleGenerativeAI:
    """The chat model used everywhere in MovinMind (`model`: another one, e.g. VISION_MODEL)."""
    return ChatGoogleGenerativeAI(
        model=model or settings.llm_model,
        temperature=settings.temperature,
        google_api_key=settings.gemini_api_key,
        max_retries=2,  # retry short network hiccups and overload automatically
        timeout=settings.llm_timeout_seconds,
        # Section 15: the longest answer it may write (output tokens cost more than input)
        max_output_tokens=settings.max_answer_tokens or None,
    )
