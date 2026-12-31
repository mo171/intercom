from langchain_openai import OpenAIEmbeddings

from app.config import Settings


def get_embeddings(settings: Settings) -> OpenAIEmbeddings:
    """The embedding model used everywhere in MovinMind (text → vector)."""
    return OpenAIEmbeddings(model=settings.embedding_model, api_key=settings.openai_api_key)
