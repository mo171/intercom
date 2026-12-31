from langchain_core.language_models import BaseChatModel
from langchain_core.retrievers import BaseRetriever
from langgraph.graph import END, START, StateGraph

from app.config import Settings
from app.graph.nodes import (
    after_choose,
    make_answer_node,
    make_choose_node,
    make_search_node,
    make_understand_node,
)
from app.graph.state import ChatState


def build_graph(retriever: BaseRetriever, llm: BaseChatModel, settings: Settings):
    """Wire the steps together:

    START → understand ─┬─ small talk, off-topic, "a person please" ──────────► END
                        └─ question ─► search ─► choose ─┬─ some help ─► answer ─► END
                                         ▲               ├─ none, first time ─┐
                                         └───────────────┼────────────────────┘
                                                         └─ none again, or no AI
                                                            replies left ─────► END

    Three model calls for an answer, one for small talk.
    """
    step = settings.step_timeout_seconds
    graph = StateGraph(ChatState)
    graph.add_node("understand", make_understand_node(llm, step))
    graph.add_node("search", make_search_node(retriever, settings.fetch_k, step))
    graph.add_node("choose", make_choose_node(llm, settings.top_k, settings.min_relevance,
                                              settings.max_retries, step))
    graph.add_node("answer", make_answer_node(llm, settings.redact,
                                              settings.answer_timeout_seconds))
    graph.add_edge(START, "understand")
    graph.add_conditional_edges(
        "understand", lambda state: "end" if state.get("outcome") else "search",
        {"end": END, "search": "search"})
    graph.add_edge("search", "choose")
    graph.add_conditional_edges("choose", after_choose,
                                {"end": END, "search": "search", "answer": "answer"})
    graph.add_edge("answer", END)
    return graph.compile()
