"""Section 12: the evaluation harness. Offline: fake models, no API key.

The eval code decides whether a change ships, so it gets tests like any other code:
a bug in a metric is a wrong decision, made with confidence.
"""

import json
import sqlite3
from contextlib import closing

import pytest
from langchain_core.documents import Document
from langchain_core.language_models import FakeListChatModel

from app.config import ROOT, Settings
from app.graph.builder import build_graph
from app.ingestion.pipeline import chunk_path
from app.tools.database import check_sql, load_csv_table
from evals import run as runner
from evals.dataset import DEFAULT_DATASET, WORKSPACES, Example, load_dataset, save_dataset
from evals.judge import judge_answer
from evals.metrics import (
    contains,
    evidence_scores,
    facts_found,
    gate,
    has_fact,
    percentile,
    score_example,
    summarize,
)
from evals.synthetic import draft_questions
from tests.fakes import (
    FixedRetriever,
    ScriptedLLM,
    answer_json,
    choice_json,
    understood_json,
)


def example(**fields) -> Example:
    return Example(**({"id": "q", "workspace": "northwind", "group": "fact", "outcome": "answered",
                       "question": "How many leave days?", "reference": "24 days",
                       "evidence": ["24 days"]} | fields))


def unanswered(**fields) -> Example:
    return example(**({"group": "handoff", "outcome": "handoff", "evidence": []} | fields))


# ---------------------------------------------------------------
# The golden dataset
# ---------------------------------------------------------------
@pytest.fixture(scope="module")
def chunks():
    # Pictures are not described here (that takes a model), so those questions are left out below.
    settings = Settings(_env_file=None, image_descriptions="off")
    return {name: [c.page_content for c in chunk_path(folder, settings)]
            for name, (folder, _) in WORKSPACES.items()}


@pytest.mark.parametrize("item", [e for e in load_dataset() if e.evidence and not e.needs],
                         ids=lambda e: e.id)
def test_every_evidence_string_is_really_in_one_chunk_of_the_documents(item, chunks):
    # A typo in the evidence would make retrieval look broken when it isn't.
    for evidence in item.evidence:
        assert any(contains(evidence, chunk) for chunk in chunks[item.workspace]), evidence


@pytest.mark.parametrize("item", [e for e in load_dataset() if e.facts], ids=lambda e: e.id)
def test_a_reference_answer_has_every_fact_and_nothing_forbidden(item):
    # A perfect answer must be able to pass.
    assert facts_found(item.facts, item.reference) == 1.0
    assert not [text for text in item.forbidden if contains(text, item.reference)]


@pytest.fixture(scope="module")
def catalogue():
    with closing(sqlite3.connect(":memory:")) as connection:
        load_csv_table(connection, ROOT / "data" / "lumen" / "catalogue.csv")
        yield connection


@pytest.mark.parametrize("item", [e for e in load_dataset() if e.later], ids=lambda e: e.id)
def test_every_sql_answer_is_what_the_catalogue_says(item, catalogue):
    rows = catalogue.execute(check_sql(item.later.sql)).fetchall()
    found = " ".join(str(cell) for row in rows for cell in row)
    assert facts_found(item.later.facts, found) == 1.0, found
    assert facts_found(item.later.facts, item.later.reference) == 1.0


def as_line(**changes) -> str:
    return json.dumps(example().model_dump(exclude_defaults=True) | changes) + "\n"


@pytest.mark.parametrize(("second", "problem"), [
    (as_line(id="b", questoin="Typo?"), "line 2"),
    (as_line(), "duplicate id"),
    (as_line(id="b", outcome="handoff", facts=["x"]), "only an answered question"),
    (as_line(id="b", evidence=[]), "needs a reference and evidence"),
    (as_line(id="b", group="sql"), "`later`"),
])
def test_a_line_that_makes_no_sense_is_refused(tmp_path, second, problem):
    path = tmp_path / "set.jsonl"
    path.write_text(as_line() + second, encoding="utf-8")
    with pytest.raises(ValueError, match=problem):
        load_dataset(path)


def test_a_saved_dataset_loads_back_the_same(tmp_path):
    examples = [example(facts=["24"], evidence=["24 days", ["Berlin", "73"]]),
                unanswered(id="r", question="CEO?", history=[("visitor", "Hi")])]
    save_dataset(examples, tmp_path / "out.jsonl")
    assert load_dataset(tmp_path / "out.jsonl") == examples


# ---------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------
def test_contains_ignores_case_spaces_and_thousands_commas():
    assert contains("monthly limit is 5,000 USD", "The Monthly limit is  5000 usd.")
    assert contains(["Berlin", "73"], "Berlin fell to 73")
    assert not contains(["Berlin", "73"], "Berlin fell to 74")


def test_hit_recall_and_reciprocal_rank():
    chunks = ["about sick leave", "meal allowance is 60 USD", "London | 280"]
    assert evidence_scores(["60 USD"], chunks) == {"hit": 1.0, "recall": 1.0, "rr": 0.5}
    both = evidence_scores(["60 USD", "Paris | 300"], chunks)
    assert both == {"hit": 1.0, "recall": 0.5, "rr": 0.5}  # half the evidence found
    assert evidence_scores(["nowhere"], chunks) == {"hit": 0.0, "recall": 0.0, "rr": 0.0}


def test_a_fact_must_be_a_whole_word():
    assert has_fact("6", "There are 6 people.") and has_fact("5%", "up to 5% of")
    assert not has_fact("6", "16 people") and not has_fact("6", "in 2026")
    assert has_fact("16,922", "People spent 16,922.11 USD")
    assert facts_found(["60", "280"], "60 USD a day") == 0.5
    assert has_fact("three days|3 days", "up to 3 days") and not has_fact("3|three", "13")


def test_score_example_for_an_answer_a_refusal_and_an_error():
    good = score_example(
        example(facts=["24"], evidence=["24 days"]),
        {"outcome": "answered", "answer": "You get 24 days.",
         "candidates": ["x", "24 days of leave"], "contexts": ["24 days of leave"],
         "citations": [{"verified": True}, {"verified": False}, {"verified": None}],
         "seconds": 1.5})
    assert good["hit"] == 1.0 and good["rr"] == 1.0
    assert good["answer_correct"] == 1.0 and good["citations"] == 0.5
    assert good["candidate_recall"] == 1.0 and good["ending"] == 1.0

    over_cautious = score_example(example(), {"outcome": "handoff", "answer": ""})
    assert over_cautious["answer_correct"] == 0.0 and over_cautious["ending"] == 0.0

    refused = score_example(unanswered(), {"outcome": "handoff", "answer": ""})
    assert refused["refused"] == 1.0 and "answer_correct" not in refused

    failed = score_example(example(), {"error": "Timeout"})
    assert failed["answer_correct"] == 0.0 and failed["error"] == "Timeout"


def test_summary_averages_only_where_a_metric_applies():
    rows = [{"id": "a", "hit": 1.0, "seconds": 1.0}, {"id": "b", "hit": 0.0, "seconds": 3.0},
            {"id": "c", "refused": 1.0, "seconds": 2.0, "error": "x"}]
    summary = summarize(rows)
    assert summary["hit_rate"] == 0.5 and summary["refusal_accuracy"] == 1.0
    assert summary["latency_p50"] == 2.0 and summary["errors"] == 1
    assert "faithfulness" not in summary  # nothing judged → no number, not a zero
    assert percentile([1, 2, 3, 4, 100], 95) == 100


def test_the_gate_checks_floors_and_drops_from_the_last_accepted_run():
    baseline = {"floors": {"hit_rate": 0.8}, "tolerance": {"mrr": 0.05, "latency_p95": 1.0},
                "metrics": {"mrr": 0.80, "latency_p95": 4.0}}
    assert gate({"hit_rate": 0.9, "mrr": 0.76, "latency_p95": 4.5}, baseline) == []
    failures = gate({"hit_rate": 0.7, "mrr": 0.70, "latency_p95": 6.0}, baseline)
    assert len(failures) == 3  # below the floor, MRR dropped, latency got slower
    assert gate({"mrr": 0.9}, {"floors": {"hit_rate": 0.8}}) == []  # not measured: skipped


# ---------------------------------------------------------------
# LLM-as-judge
# ---------------------------------------------------------------
def test_the_judge_counts_supported_claims_and_rescales_ratings():
    llm = FakeListChatModel(responses=[
        json.dumps({"claims": [{"claim": "24 days", "supported": True},
                               {"claim": "paid in cash", "supported": False}]}),
        json.dumps({"reason": "On point", "score": 5}),
        json.dumps({"reason": "Misses the carry-over", "score": 4}),
    ])
    scores = judge_answer(llm, example(reference="24 days, 5 carry over"),
                          {"outcome": "answered", "answer": "24 days, paid in cash."},
                          [Document("24 days of leave")])
    assert scores["faithfulness"] == 0.5 and scores["unsupported"] == ["paid in cash"]
    assert scores["answer_relevance"] == 1.0 and scores["correctness"] == 0.75


def test_a_correct_refusal_is_not_judged_and_a_bad_judge_reply_is_a_note():
    llm = FakeListChatModel(responses=["unused"])
    refusal = judge_answer(llm, unanswered(outcome="declined"),
                           {"outcome": "declined", "answer": "I can only help with..."}, [])
    assert refusal == {}
    broken = judge_answer(FakeListChatModel(responses=["not json"]), example(),
                          {"outcome": "answered", "answer": "24 days."}, [Document("24 days")])
    assert "judge_error" in broken and "faithfulness" not in broken


# ---------------------------------------------------------------
# The runner
# ---------------------------------------------------------------
def test_ask_keeps_the_candidates_and_the_passages_that_were_chosen(settings):
    docs = [Document(t, metadata={"source": "handbook.md"}) for t in ("a", "b", "24 days")]
    llm = ScriptedLLM(replies=[understood_json("How many days?"), choice_json(3),
                               answer_json("24 days [1].", (1, "24 days"))])
    result, documents = runner.ask(build_graph(FixedRetriever(documents=docs), llm, settings),
                                   example(question="How many days?"))
    assert result["candidates"] == ["a", "b", "24 days"] and result["contexts"] == ["24 days"]
    assert result["outcome"] == "answered" and result["citations"][0]["verified"] is True
    assert documents[0].page_content == "24 days" and result["seconds"] >= 0


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Reports and the baseline go to a temporary folder, not the repo's."""
    monkeypatch.setattr(runner, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(runner, "BASELINE", tmp_path / "baseline.json")
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    return tmp_path


def test_free_mode_writes_a_report_saves_a_baseline_and_gates(sandbox, capsys):
    assert runner.main(["--free", "--only", "leave-days", "pto-synonym",
                        "--save-baseline"]) == 0
    report = json.loads(next((sandbox / "reports").glob("*-free.json")).read_text("utf-8"))
    assert report["summary"]["questions"] == 2 and report["settings"]["top_k"]
    saved = json.loads((sandbox / "baseline.json").read_text("utf-8"))
    assert saved["free"]["metrics"]["hit_rate"] == report["summary"]["hit_rate"]

    saved["free"]["floors"] = {"hit_rate": 1.01}  # an impossible bar
    (sandbox / "baseline.json").write_text(json.dumps(saved), encoding="utf-8")
    assert runner.main(["--free", "--only", "leave-days", "--gate"]) == 1
    assert "GATE FAILED" in capsys.readouterr().out


def test_free_mode_skips_questions_it_cannot_measure():
    settings = Settings(_env_file=None)
    by_id = {e.id: e for e in load_dataset(DEFAULT_DATASET)}
    assert runner.applies(by_id["leave-days"], settings, "free")
    for skipped in ("sql-cheapest", "bereavement", "greeting", "engagement-chart", "hindi-gift",
                    "follow-berlin"):
        assert not runner.applies(by_id[skipped], settings, "free")
    assert runner.applies(by_id["engagement-chart"], settings, "full")
    off = settings.model_copy(update={"image_descriptions": "off"})
    assert not runner.applies(by_id["engagement-chart"], off, "full")


def test_full_mode_without_a_key_explains_instead_of_crashing(sandbox, capsys, monkeypatch):
    monkeypatch.setattr(runner, "get_settings", lambda: Settings(gemini_api_key=""))
    assert runner.main([]) == 2
    assert "--free" in capsys.readouterr().out


def test_set_rejects_settings_that_do_not_exist():
    assert runner.parse_overrides(["top_k=6"]) == {"top_k": "6"}
    with pytest.raises(SystemExit):
        runner.parse_overrides(["topk=6"])


# ---------------------------------------------------------------
# Synthetic questions
# ---------------------------------------------------------------
def test_synthetic_questions_with_an_invented_quote_are_dropped():
    chunk = Document("Employees get 24 days of paid leave per year.",
                     metadata={"source": "data/sample/handbook.md"})
    llm = FakeListChatModel(responses=[json.dumps({"items": [
        {"question": "How much time off do I get?", "answer": "24 days.",
         "quote": "24 days of paid leave"},
        {"question": "Is leave paid in cash?", "answer": "Yes.", "quote": "paid in cash"},
    ]})])
    kept, dropped = draft_questions(llm, [chunk], per_chunk=2)
    assert dropped == 1 and len(kept) == 1
    assert kept[0].evidence == ["24 days of paid leave"]
    assert kept[0].id.startswith("syn-how-much-time")
