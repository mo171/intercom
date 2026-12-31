"""Snapshot tests. What EXACTLY does the model receive?

The prompt files are only half of a request. Code fills them in: numbers the passages, labels
their sources, writes down who said what. A change there silently changes every prompt, and with
it the answers. So each test compares what the model was sent with a file in tests/snapshots/. If
a change is intended:

    uv run pytest tests/test_snapshots.py --update-snapshots
    git diff tests/snapshots/          # read it: this is what the model will now see
"""

from langchain_core.documents import Document

from app.generation.generator import write_sql
from app.generation.prompts import Turn
from app.graph.builder import build_graph
from tests.fakes import (
    FixedRetriever,
    ScriptedLLM,
    answer_json,
    choice_json,
    run_graph,
    understood_json,
)

PASSAGES = [
    Document("You can return any lamp within 30 days of delivery.",
             metadata={"source": "help.md", "section": "Returns"}),
    Document("Standard delivery costs ₹99.", metadata={"source": "prices.pdf", "page": 3}),
]
HISTORY = [Turn("visitor", "Hi, I bought a lamp."), Turn("agent", "Lovely! How can I help?"),
           Turn("team", "Priya here, I'm reading along.")]


def test_the_three_requests_of_an_answer(settings, snapshot):
    llm = ScriptedLLM(replies=[understood_json("How long can I return a lamp?"), choice_json(1, 2),
                               answer_json("30 days [1].", (1, "30 days"))])
    run_graph(build_graph(FixedRetriever(documents=PASSAGES), llm, settings),
              "How long can I return it?", history=HISTORY)
    for name, prompt in zip(("understand", "choose", "answer"), llm.prompts, strict=True):
        snapshot(name, prompt)


def test_the_sql_request(snapshot):
    llm = ScriptedLLM(replies=["SELECT COUNT(*) FROM offices"])
    schema = "CREATE TABLE offices (office TEXT, city TEXT, parking TEXT)"
    write_sql(llm, "How many offices are there?", schema, feedback="")
    snapshot("sql", llm.prompts[0])
