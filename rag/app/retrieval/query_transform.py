"""A follow-up like "and in Berlin?" finds nothing by itself. With a conversation before it,
the question is first rewritten to stand alone: "Is there car parking in Berlin?"."""

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.output_parsers import StrOutputParser

from app.generation.generator import recent
from app.generation.prompts import REWRITE_PROMPT


def standalone_question(
    llm: BaseChatModel, question: str, history: list[BaseMessage] | None
) -> str:
    """'Can I carry them forward?' + history → 'Can I carry unused paid leave days forward?'"""
    if not history:
        return question  # nothing to resolve: save an LLM call
    chain = REWRITE_PROMPT | llm | StrOutputParser()
    return chain.invoke({"question": question, "history": recent(history)}).strip() or question
