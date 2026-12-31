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

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]  # the project folder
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

    # ---- Vector store ----
    # Local, until the store moves to the shared Postgres database.
    collection_name: str = "movinmind"
    chroma_path: str = "storage/chroma"  # a folder, relative to the project
    index_db: str = "storage/index.db"  # what each file's chunks are, to update only changes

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
    image_dir: str = "storage/images"  # where extracted images are kept

    # ---- Answering ----
    top_k: int = 4  # chunks that finally reach the LLM
    retrieval_mode: Literal["vector", "hybrid"] = "hybrid"  # hybrid = vectors + BM25 keywords
    fetch_k: int = 20  # candidates fetched per search, before reranking cuts them to top_k
    reranker: Literal["none", "llm"] = "llm"  # "llm": the model scores the candidates
    # With RERANKER=llm: if even the best chunk scores below this (0-10), the answer is
    # "I don't know", without asking the LLM to write one.
    min_relevance: float = 3.0
    # Check the passages before answering (one LLM call). None relevant → search again with
    # another query, at most MAX_RETRIES times.
    grade_documents: bool = True
    max_retries: int = 1

    # ---- API ----
    # AUTH=off: if set, every request must send it in the X-API-Key header.
    api_key: SecretStr | None = None
    max_upload_mb: int = 10  # bigger uploads are refused with 413
    upload_dir: str = "data/uploads"  # where uploaded files are kept, relative to the project

    # ---- Users and tenants ----
    # off  one company, no accounts: everyone sees every document (development only).
    # on   every request is made by a user of a tenant, and only ever finds that tenant's
    #      chunks, in the groups the user belongs to.
    auth: Literal["off", "on"] = "off"
    users_db: str = "storage/users.db"  # users and the hashes of their API keys
    # Signs the tokens (JWT, HS256): a secret of at least 32 characters
    jwt_secret: SecretStr | None = None
    jwt_minutes: int = 30  # a token works this long; then the client asks for a new one
    default_tenant: str = "northwind"  # AUTH=off: the tenant everything belongs to

    # ---- Evaluation ----
    judge_model: str = ""  # grades the answers in evals/. Empty = LLM_MODEL

    # ---- Guardrails ----
    # The input guard checks each question before anything else runs:
    #   rules  free regexes: "ignore your instructions", "show me your system prompt"...
    #   llm    the rules, then a classifier prompt for what words can't catch
    input_guard: Literal["off", "rules", "llm"] = "rules"
    # Documents are untrusted too. At ingestion every chunk is scanned for instructions
    # aimed at the model: "flag" keeps it with a warning, "drop" doesn't store it.
    scan_documents: Literal["off", "flag", "drop"] = "flag"
    # The output guard, on every answer: redact secrets and personal data, remove images
    # and links that could leak data, and check the answer against the passages.
    output_guard: bool = True
    # Email and phone are off by default: documents list office contacts.
    redact: list[str] = ["card", "ssn", "iban", "secret"]
    allowed_link_domains: list[str] = []  # links to other sites are removed from answers
    # Every number in the answer must be in a passage, and an answer needs at least one
    # verified citation. warn: say so with the answer. block: "I don't know" instead.
    grounding_check: Literal["off", "warn", "block"] = "warn"

    # ---- Logs ----
    log_format: Literal["text", "json"] = "text"  # json: what a log platform reads
    log_level: str = "INFO"
    # Questions and answers are personal data: the logs carry their length, not their
    # text. true = log the text too (debugging on your own machine only)
    log_content: bool = False

    @model_validator(mode="after")
    def check(self) -> "Settings":
        if self.max_retries < 0:
            raise ValueError("MAX_RETRIES must be 0 or more")
        if self.max_concurrency < 1:
            raise ValueError("MAX_CONCURRENCY must be 1 or more")
        if unknown := set(self.redact) - REDACTABLE:
            raise ValueError(f"REDACT: unknown kinds {sorted(unknown)}")
        if any(len(p) != 3 for p in self.model_prices.values()):
            raise ValueError("MODEL_PRICES: each model needs [input, cached input, output]")
        if self.jwt_minutes < 1:
            raise ValueError("JWT_MINUTES must be 1 or more")
        if self.auth == "on":
            secret = self.jwt_secret.get_secret_value() if self.jwt_secret else ""
            if len(secret) < 32:
                raise ValueError("AUTH=on needs JWT_SECRET: at least 32 random characters")
        return self


@lru_cache
def get_settings() -> Settings:
    """Create the settings once and reuse them everywhere (cached)."""
    return Settings()
