from langchain_core.language_models import BaseChatModel
from langchain_core.retrievers import BaseRetriever
from langgraph.graph import StateGraph

from app.config import Settings
from app.graph.guards import add_guards
from app.graph.nodes import (
    make_chat_node,
    make_generate_node,
    make_grade_node,
    make_pick_after_grade,
    make_rerank_node,
    make_retrieve_node,
    make_retry_node,
    make_route_node,
    make_transform_node,
)
from app.graph.state import ChatState
from app.guardrails import InputGuard, OutputGuard
from app.retrieval.reranker import Reranker, get_reranker
from app.retrieval.retriever import make_retriever


def build_graph(
    llm: BaseChatModel,
    retriever: BaseRetriever,
    *,
    reranker: Reranker | None = None,
    top_k: int | None = None,
    min_relevance: float | None = None,
    grade: bool = False,
    max_retries: int = 1,
    input_guard: InputGuard | None = None,
    output_guard: OutputGuard | None = None,
):
    """Wire the steps together:

    START → guard_input → route ─┬─ chat ──────► chat ─────────────────────► guard_output
                                 └─ documents ─► transform → retrieve → rerank → grade
                                                                ▲                  │
                                                                └──── retry ◄──────┤
                                                    guard_output ◄─ generate ◄─────┘

    The guards and the grading are there only when they are switched on.
    """
    graph = StateGraph(ChatState)
    graph.add_node("route", make_route_node(llm))
    graph.add_node("chat", make_chat_node(llm))
    graph.add_node("transform", make_transform_node(llm))
    graph.add_node("retrieve", make_retrieve_node(retriever))
    graph.add_node("rerank", make_rerank_node(reranker, top_k))
    graph.add_node("generate", make_generate_node(llm, min_relevance))

    # START → guard_input → route, and every answer → guard_output → END
    end = add_guards(graph, "route", input_guard, output_guard)
    graph.add_conditional_edges("route", lambda state: state["route"],
                                {"chat": "chat", "documents": "transform"})
    graph.add_edge("chat", end)
    graph.add_edge("transform", "retrieve")
    graph.add_edge("retrieve", "rerank")
    if grade:  # check the passages before answering
        graph.add_node("grade", make_grade_node(llm, min_relevance))
        graph.add_node("retry", make_retry_node(llm))
        graph.add_edge("rerank", "grade")
        graph.add_conditional_edges("grade", make_pick_after_grade(max_retries),
                                    ["generate", "retry"])
        graph.add_edge("retry", "retrieve")
    else:
        graph.add_edge("rerank", "generate")
    graph.add_edge("generate", end)
    return graph.compile()


def graph_from_store(vector_store, llm: BaseChatModel, settings: Settings):
    """The graph around an existing vector store, as the settings say."""
    return build_graph(
        llm,
        make_retriever(vector_store, settings),
        reranker=get_reranker(settings, llm),
        top_k=settings.top_k,
        # Only the LLM reranker's 0-10 scores have a meaning we can set a bar on.
        min_relevance=settings.min_relevance if settings.reranker == "llm" else None,
        grade=settings.grade_documents,
        max_retries=settings.max_retries,
        **make_guards(settings, llm),
    )


def make_guards(settings: Settings, llm: BaseChatModel) -> dict:
    """INPUT_GUARD and OUTPUT_GUARD → the guards build_graph() takes."""
    input_guard = None if settings.input_guard == "off" else InputGuard(settings.input_guard, llm)
    output_guard = OutputGuard.from_settings(settings) if settings.output_guard else None
    return {"input_guard": input_guard, "output_guard": output_guard}
