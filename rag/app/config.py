"""
All settings live here, in one place.

Values come from environment variables or the .env file in the project root. No other module
reads os.environ directly:

    from app.config import get_settings
    settings = get_settings()
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]  # the project folder
# Where chats may be recorded: this computer, and the Phoenix container beside the service
THIS_COMPUTER = {"localhost", "127.0.0.1", "::1", "phoenix"}
REDACTABLE = {"card", "ssn", "iban", "secret", "email", "phone"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "MovinMind"

    # ---- Models (Google Gemini) ----
    # SecretStr hides the key when printed or logged: it shows '**********'.
    gemini_api_key: SecretStr | None = None
    llm_model: str = "gemini-3.1-flash-lite"
    llm_timeout_seconds: float = 30.0  # one model call; then it counts as unavailable
    # They answer visitors when LLM_MODEL is over its limit or down, in this order. Empty = none
    backup_models: str = "gemini-3.5-flash-lite,gemini-3.8-flash"
    first_model_timeout_seconds: float = 7.0  # then a backup model gets the call
    temperature: float = 0.0
    max_answer_tokens: int = 0  # the longest answer the model may write. 0 = no limit
    max_concurrency: int = 8  # model calls run at once by batches (ingestion)
    embedding_model: str = "gemini-embedding-2"
    embedding_dimensions: int = 1024  # numbers per vector: the size of the database column
    # Google counts each passage as a request. Its free tier allows 100 a minute, shared with
    # visitors' questions, so uploads stay below it. 0 = no limit (a paid key)
    embed_passages_per_minute: int = 80
    # Prices per 1M tokens, on top of the built-in ones (app/usage/prices.py), as JSON:
    # {"gemini-3.1-flash-lite": [0.25, 0.025, 1.50]}  input, cached input, output
    model_prices: dict[str, list[float]] = {}

    # ---- Database and files: MovinDesk's own ----
    # The `rag_service` user of the Postgres database (Neon's pooled address)
    database_url: SecretStr | None = None
    # The bucket the website uploads files to
    uploads_bucket: str = "uploads"
    aws_region: str = ""
    aws_endpoint_url_s3: str = ""
    aws_access_key_id: str = ""
    aws_secret_access_key: SecretStr = SecretStr("")
    max_source_mb: int = 10  # the website's limit too: a bigger file is refused

    # ---- Ingestion ----
    # How documents are cut into chunks: "fixed", "recursive" or "markdown" (by section).
    chunk_strategy: Literal["fixed", "recursive", "markdown"] = "markdown"
    chunk_size: int = 800  # max characters per chunk
    chunk_overlap: int = 150  # characters shared by neighbouring chunks
    # Contextual chunks: "off", "headers" (prepend title + section, free)
    # or "llm" (the LLM writes a one-line context per chunk, costs one call per chunk).
    contextual_chunks: Literal["off", "headers", "llm"] = "off"
    # PDF pages: "text" reads plain text; "layout" also finds the tables, each kept whole
    pdf_parser: Literal["text", "layout"] = "layout"
    # Pictures in PDFs, and image files: "llm" has a vision model describe each in words,
    # which are then searched like any chunk. One call per picture, at ingestion only.
    image_descriptions: Literal["off", "llm"] = "llm"
    vision_model: str = ""  # the model that reads images. Empty = LLM_MODEL

    # Limits per source. What is left out is written on the source, never silent.
    max_pages: int = 300  # PDF pages or slides
    max_table_rows: int = 5_000
    max_pictures: int = 40  # pictures and scanned pages: one model call each
    max_passages: int = 1_000  # about 12 minutes of embedding on the free tier
    # PDF, Office, HTML and picture files are opened in a process of their own (sandbox.py)
    isolate_parsing: bool = True
    parse_timeout_seconds: float = 240.0
    parse_memory_mb: int = 1_500  # Linux only

    # ---- Answering ----
    fetch_k: int = 20  # candidates per message, found by meaning and by keywords
    top_k: int = 6  # passages the answer may be written from
    min_relevance: float = 4.0  # 0 to 10: a passage scored lower doesn't help
    max_retries: int = 1  # nothing helps: search again with other words, this many times
    # A step that takes longer fails, and the website hands the visitor to a person.
    step_timeout_seconds: float = 18.0  # understand, search, choose: each
    answer_timeout_seconds: float = 40.0

    # Two services run from this one image, so a heavy file can't slow a chat:
    #   answer  /v1/answer and /v1/suggest     ingest  /v1/ingest and /v1/suggested-questions
    serve: Literal["all", "answer", "ingest"] = "all"

    # ---- Who may call ----
    # The website's public keys, "<id>:<public>", separated by commas. Every request needs a
    # pass signed with one of them (app/auth/passes.py).
    rag_public_keys: str = ""

    # ---- Evaluation ----
    # Grades the answers in evals/. Not the model that answers: none marks its own work
    judge_model: str = "gemini-3.5-flash-lite"

    # ---- Guardrails ----
    # Documents are untrusted too. At ingestion every chunk is scanned for instructions
    # aimed at the model: "flag" keeps it with a warning, "drop" doesn't store it.
    scan_documents: Literal["off", "flag", "drop"] = "flag"
    # Found in an answer, these stop it. Email and phone are not on the list: documents hold
    # the business's own contacts, and an answer may only repeat what a passage says.
    redact: list[str] = ["card", "ssn", "iban", "secret"]

    # ---- Logs ----
    log_format: Literal["text", "json"] = "text"  # json: what a log platform reads
    log_level: str = "INFO"
    # Questions and answers are personal data: the logs carry their length, not their
    # text. true = log the text too (debugging on your own machine only)
    log_content: bool = False
    # Record every chat in Phoenix, e.g. http://localhost:6006. Empty = off. It stores what
    # visitors wrote, so it only takes an address on this computer (observability/tracing.py)
    phoenix_url: str = ""
    phoenix_api_key: SecretStr = SecretStr("")

    @model_validator(mode="after")
    def check(self) -> "Settings":
        if self.max_retries < 0:
            raise ValueError("MAX_RETRIES must be 0 or more")
        if self.max_concurrency < 1:
            raise ValueError("MAX_CONCURRENCY must be 1 or more")
        if unknown := set(self.redact) - REDACTABLE:
            raise ValueError(f"REDACT: unknown kinds {sorted(unknown)}")
        if self.phoenix_url and urlsplit(self.phoenix_url).hostname not in THIS_COMPUTER:
            raise ValueError("PHOENIX_URL must be on this computer: it records what visitors say")
        if any(len(p) != 3 for p in self.model_prices.values()):
            raise ValueError("MODEL_PRICES: each model needs [input, cached input, output]")
        return self


@lru_cache
def get_settings() -> Settings:
    """Create the settings once and reuse them everywhere (cached)."""
    return Settings()
