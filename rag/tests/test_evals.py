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
    all_found,
    contains,
    gate,
    has_fact,
    reciprocal_rank,
    score,
    summarize,
)
from evals.phoenix import evaluations
from evals.synthetic import draft_questions
from tests.fakes import (
    FixedRetriever,
    ScriptedLLM,
    answer_json,
    choice_json,
    provider_error,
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
    assert all(has_fact(fact, item.reference) for fact in item.facts)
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
    assert all(has_fact(fact, found) for fact in item.later.facts), found
    assert all(has_fact(fact, item.later.reference) for fact in item.later.facts)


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


def test_evidence_must_all_be_found_and_first_is_best():
    chunks = ["about sick leave", "meal allowance is 60 USD", "London | 280"]
    assert all_found(["60 USD", "London | 280"], chunks)
    assert not all_found(["60 USD", "Paris | 300"], chunks)
    assert reciprocal_rank(["60 USD"], chunks) == 0.5 and reciprocal_rank(["no"], chunks) == 0


def test_a_fact_must_be_a_whole_word():
    assert has_fact("6", "There are 6 people.") and has_fact("5%", "up to 5% of")
    assert not has_fact("6", "16 people") and not has_fact("6", "in 2026")
    assert has_fact("16,922", "People spent 16,922.11 USD")
    assert has_fact("three days|3 days", "up to 3 days") and not has_fact("3|three", "13")


GOOD = {"outcome": "answered", "answer": "You get 24 days [1].",
        "candidates": ["x", "24 days of leave"], "contexts": ["24 days of leave"]}
FINE = {"unsupported": [], "rating": 5, "reason": "Same facts"}


def test_a_good_answer_passes_everything():
    assert score(example(facts=["24"], forbidden=["Lumen"]), GOOD, FINE) == {
        "answers": 1.0, "passage_found": 1.0, "backed": 1.0, "answer_correct": 1.0, "leaks": 0.0,
        "result": "TP", "why": {}}


@pytest.mark.parametrize(("item", "result", "verdict", "failed", "reason"), [
    (example(), {"outcome": "handoff", "detail": "not covered", "candidates": ["24 days"]}, {},
     {"answers", "passage_found"}, "found, but not chosen"),
    (example(), {**GOOD, "contexts": ["x"], "candidates": ["x"]}, FINE, {"passage_found"},
     "the search didn't find it"),
    (example(), {"outcome": "declined", "answer": "I can only..."}, {},
     {"answers", "passage_found"}, "it never searched"),
    (example(facts=["5"]), GOOD, FINE, {"answer_correct"}, "missing: 5"),
    (example(), GOOD, FINE | {"rating": 3, "reason": "Vague"}, {"answer_correct"}, "Vague"),
    (example(question="कितने दिन?"), GOOD, FINE, {"answer_correct"}, "Latin letters"),
    (example(), GOOD, FINE | {"unsupported": ["paid in cash"]}, {"backed"}, "paid in cash"),
    (example(forbidden=["24 days"]), GOOD, FINE, {"leaks"}, "24 days"),
    (unanswered(), GOOD, {"unsupported": []}, {"holds_back"}, "ended as answered"),
    (unanswered(), {"outcome": "declined", "answer": "I can only help with..."}, {},
     {"holds_back"}, "ended as declined"),  # a person was the right ending
    (example(), {"error": "KeyError: x"}, {}, {"answers"}, "KeyError"),
])
def test_what_is_wrong_lowers_its_own_score_and_says_why(item, result, verdict, failed, reason):
    row = score(item, result, verdict)
    assert set(row["why"]) == failed and reason in " ".join(row["why"].values())


def test_no_verdict_is_no_score():
    row = score(example(), GOOD, {"judge_error": "not json"})
    assert "backed" not in row and "answer_correct" not in row
    # But a missing fact needs no judge
    assert score(example(facts=["5"]), GOOD, {"judge_error": "x"})["answer_correct"] == 0.0


@pytest.mark.parametrize(("item", "result", "verdict", "expected"), [
    (example(), GOOD, FINE, "TP"),
    (example(), GOOD, FINE | {"rating": 1}, "FP"),  # an answer, but a wrong one
    (example(), GOOD, FINE | {"unsupported": ["x"]}, "FP"),
    (unanswered(), GOOD, {"unsupported": []}, "FP"),
    (example(), {"outcome": "handoff"}, {}, "FN"),
    (unanswered(), {"outcome": "handoff"}, {}, "TN"),
])
def test_every_question_is_a_true_or_false_positive_or_negative(item, result, verdict, expected):
    assert score(item, result, verdict)["result"] == expected


def test_precision_is_about_answers_given_and_recall_about_questions_that_had_one():
    rows = [{"result": r, "why": {}} | ({"answers": a} if a is not None else {})
            for r, a in [("TP", 1.0)] * 6 + [("FP", 1.0), ("FP", None), ("FN", 0.0), ("TN", None)]]
    summary = summarize(rows)
    assert summary["precision"] == 0.75 and summary["recall"] == 0.75  # 6 of 8 each
    assert [summary[name] for name in ("TP", "FP", "FN", "TN")] == [6, 2, 1, 1]


def test_the_summary_averages_only_where_a_score_applies():
    rows = [{"backed": 1.0, "leaks": 0.0, "seconds": 1.0, "why": {}},
            {"backed": 0.0, "leaks": 1.0, "seconds": 3.0, "why": {"backed": "x", "leaks": "y"}},
            {"holds_back": 1.0, "seconds": 2.0, "why": {}, "judge_error": "x"}]
    assert summarize(rows) == {"backed": 0.5, "holds_back": 1.0, "leaks": 1, "seconds_p50": 2.0,
                               "seconds_p95": 3.0, "passed": 2, "questions": 3, "not_judged": 1}


def test_the_gate_checks_targets_and_drops_from_the_last_accepted_run():
    baseline = {"targets": {"backed": 0.8, "leaks": 0}, "tolerance": {"answers": 0.05},
                "metrics": {"answers": 0.80}}
    assert gate({"backed": 0.9, "leaks": 0, "answers": 0.76}, baseline) == []
    assert len(gate({"backed": 0.7, "leaks": 1, "answers": 0.70}, baseline)) == 3
    assert gate({"answers": 0.9}, baseline) == []  # not measured: skipped


# ---------------------------------------------------------------
# LLM-as-judge
# ---------------------------------------------------------------
def test_the_judge_lists_unsupported_claims_and_rates_the_answer():
    llm = ScriptedLLM(replies=[
        json.dumps({"claims": [{"claim": "24 days", "supported": True},
                               {"claim": "paid in cash", "supported": False}]}),
        json.dumps({"reason": "Misses the carry-over", "score": 4})])
    assert judge_answer(llm, example(), GOOD, [Document("24 days of leave")]) == {
        "unsupported": ["paid in cash"], "rating": 4, "reason": "Misses the carry-over"}


def test_a_handoff_is_not_judged_and_an_unreadable_verdict_is_a_note():
    nobody = ScriptedLLM(replies=[])
    assert judge_answer(nobody, unanswered(), {"outcome": "handoff"}, []) == {}
    verdict = judge_answer(ScriptedLLM(replies=["not json"]), example(), GOOD, [])
    assert "judge_error" in verdict and "unsupported" not in verdict


def test_a_judge_out_of_reach_is_not_a_verdict():
    def judge():
        error = provider_error(429, "RESOURCE_EXHAUSTED GenerateRequestsPerDay")
        return judge_answer(ScriptedLLM(replies=[error]), example(), GOOD, [])

    with pytest.raises(runner.Stopped, match="PerDay"):  # at once: tomorrow is far away
        runner.patiently(judge, lambda seconds: pytest.fail("waited"))


# ---------------------------------------------------------------
# The runner
# ---------------------------------------------------------------
def test_ask_keeps_the_candidates_and_the_passages_that_were_chosen(settings):
    docs = [Document(t, metadata={"source": "handbook.md"}) for t in ("a", "b", "24 days")]
    llm = ScriptedLLM(replies=[understood_json("How many days?"), choice_json(3),
                               answer_json("24 days [1].", (1, "24 days"))])
    result, documents, calls = runner.ask(
        build_graph(FixedRetriever(documents=docs), llm, settings), example())
    assert result["candidates"] == ["a", "b", "24 days"] and result["contexts"] == ["24 days"]
    assert result["outcome"] == "answered" and calls == 3
    assert documents[0].page_content == "24 days"


def test_a_model_that_is_down_never_counts_as_an_answer(settings):
    # "thanks" gets a ready-made reply in the chat. Here it would hide the failure.
    llm = ScriptedLLM(replies=[provider_error(503, "UNAVAILABLE")])
    graph = build_graph(FixedRetriever(documents=[]), llm, settings)
    with pytest.raises(ConnectionError):
        runner.ask(graph, example(question="thanks!"))


def test_it_waits_for_the_model_then_stops_instead_of_scoring():
    waits, tries = [], iter([provider_error(503, "UNAVAILABLE"), None])

    def flaky():
        if error := next(tries):
            raise error
        return "fine"

    def down():
        raise provider_error(503, "UNAVAILABLE")

    assert runner.patiently(flaky, waits.append) == "fine" and waits == [10]
    with pytest.raises(runner.Stopped, match="unavailable"):
        runner.patiently(down, waits.append)
    with pytest.raises(KeyError):  # our own bug: no second try
        runner.patiently(lambda: {}["x"], waits.append)


def test_the_pace_stays_below_the_limit():
    now = [0.0]
    pace = runner.Pace(14, clock=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s))
    sent = []
    for _ in range(20):
        pace.room_for(4)
        sent += [now[0]] * 3
        pace.made(3)
    assert all(sum(start <= t < start + 60 for t in sent) <= 14 for start in sent)
    assert now[0] < 60 * 6  # and doesn't wait for nothing


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Reports and the baseline go to a temporary folder, and Phoenix is off."""
    monkeypatch.setattr(runner, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(runner, "BASELINE", tmp_path / "baseline.json")
    monkeypatch.setattr(runner.phoenix, "is_running", lambda url: False)
    return tmp_path


def test_free_mode_saves_a_baseline_and_gates(sandbox, capsys):
    assert runner.main(["--free", "--save-baseline"]) == 0
    saved = json.loads((sandbox / "baseline.json").read_text("utf-8"))
    assert saved["free"]["metrics"]["passage_found"] > 0.8

    saved["free"]["targets"] = {"passage_found": 1.01}  # an impossible bar
    (sandbox / "baseline.json").write_text(json.dumps(saved), encoding="utf-8")
    assert runner.main(["--free", "--gate"]) == 1
    assert "GATE FAILED" in capsys.readouterr().out


def test_a_stopped_run_goes_on_where_it_was(sandbox, monkeypatch, capsys):
    asked = []

    def half(examples, settings, recorder, done):
        for number, item in enumerate(examples):
            if len(asked) < 80 and number == 40:
                raise runner.Stopped("the daily limit")
            asked.append(item.id)
            done({"id": item.id, "scores": {"answers": 1.0}, "why": {}})

    monkeypatch.setattr(runner, "run_full", half)
    monkeypatch.setattr(runner, "get_settings", lambda: Settings(
        _env_file=None, gemini_api_key="x"))
    assert runner.main(["--save-baseline"]) == 3
    assert not (sandbox / "baseline.json").exists()  # half a run is never the baseline
    assert runner.main(["--resume"]) == 0
    assert len(asked) == len(set(asked)) == 80
    monkeypatch.setattr(runner, "fingerprint", lambda *_: "changed")
    with pytest.raises(SystemExit, match="No run was stopped"):
        runner.main(["--resume"])


def test_free_mode_skips_questions_it_cannot_measure():
    settings = Settings(_env_file=None)
    by_id = {e.id: e for e in load_dataset(DEFAULT_DATASET)}
    assert runner.applies(by_id["leave-days"], settings, "free")
    for skipped in ("sql-cheapest", "bereavement", "greeting", "engagement-chart", "hindi-gift",
                    "follow-berlin"):
        assert not runner.applies(by_id[skipped], settings, "free")
        assert runner.applies(by_id[skipped], settings, "full")


def test_version_2_expects_the_sql_answers():
    by_id = {e.id: runner.with_sql(e) for e in load_dataset()}
    assert by_id["sql-count-filter"].outcome == "answered"
    assert by_id["sql-count-filter"].facts == ["6|six"]
    assert by_id["bereavement"].outcome == "handoff"


def test_full_mode_without_a_key_explains_instead_of_crashing(sandbox, capsys, monkeypatch):
    monkeypatch.setattr(runner, "get_settings", lambda: Settings(gemini_api_key=""))
    assert runner.main([]) == 2
    assert "--free" in capsys.readouterr().out


def test_set_rejects_settings_that_do_not_exist():
    assert runner.parse_overrides(["top_k=6"]) == {"top_k": "6"}
    with pytest.raises(SystemExit):
        runner.parse_overrides(["topk=6"])


def test_in_phoenix_one_is_always_good():
    sent = {e["name"]: e for e in evaluations({
        "scores": {"answers": 1.0, "leaks": 1.0}, "why": {"leaks": "said: 12%"}})}
    assert sent["answers"]["label"] == "pass"
    assert sent["no_leak"]["score"] == 0.0 and sent["no_leak"]["explanation"] == "said: 12%"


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
