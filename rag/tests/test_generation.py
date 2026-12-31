"""Prompt files, evidence, the sentence-by-sentence writer, and short replies. All offline."""

import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.generation import prompts
from app.generation.answer import CannotAnswer, Quote, Writer, decide, partial
from app.generation.citations import quote_in
from app.generation.prompts import PROMPT_DIR, load_prompt, versions
from app.generation.replies import short_reply
from app.guardrails import AnswerCheck, NotBacked
from tests.fakes import PERSONA, passages

RETURNS = "You can return any lamp within 30 days of delivery for a full refund."
DELIVERY = "Standard delivery takes 3 to 5 working days and costs ₹99."
DOCS = passages(RETURNS, DELIVERY)


# ---------------------------------------------------------------
# Prompt files
# ---------------------------------------------------------------
@pytest.mark.parametrize("path", sorted(PROMPT_DIR.glob("*.yaml")), ids=lambda p: p.name)
def test_every_prompt_file_loads_and_matches_its_name(path):
    name, version, _ = path.name.split(".")
    prompt = load_prompt(name, version)
    assert (prompt.name, prompt.version) == (name, version)
    assert prompt.description and prompt.system and prompt.human
    assert prompt.template().input_variables or name == "describe_image"


def test_latest_is_the_highest_version(tmp_path, monkeypatch):
    for version in ("v2", "v10", "v9"):  # by number: v10 comes after v9
        (tmp_path / f"demo.{version}.yaml").write_text(
            f"name: demo\nversion: {version}\nsystem: s\nhuman: h\n", encoding="utf-8")
    monkeypatch.setattr(prompts, "PROMPT_DIR", tmp_path)
    assert versions("demo") == ["v2", "v9", "v10"]
    assert load_prompt("demo").version == "v10"


def test_unknown_version_lists_the_available_ones():
    with pytest.raises(ValueError, match="Available: latest, v1"):
        load_prompt("answer", "v99")


# ---------------------------------------------------------------
# Evidence
# ---------------------------------------------------------------
def test_quote_with_words_left_out():
    assert quote_in("You can return any lamp … for a full refund", RETURNS)
    assert not quote_in("You can return … 90 days", RETURNS)
    assert not quote_in("…", RETURNS)


def test_formatting_does_not_make_a_quote_false():
    assert quote_in("**30 days** of delivery", RETURNS)
    assert quote_in("Nova 3999", "| Nova | 3999 |")  # a table row
    assert quote_in("can’t be returned", "Clearance items can't be returned.")


def test_only_true_quotes_count_as_evidence():
    quotes = [Quote(passage=1, quote="within 90 days"), Quote(passage=2, quote="costs ₹99"),
              Quote(passage=9, quote="costs ₹99"), Quote(passage=2, quote="3 to 5 working days")]
    assert decide(quotes, "", True, DOCS) == {2: "costs ₹99"}  # the first true one per passage


# ---------------------------------------------------------------
# The writer
# ---------------------------------------------------------------
def write(answer: str, *, markers=True, evidence=None, step=1):
    """The answer, arriving `step` characters at a time → (what was written, the pieces)."""
    pieces: list[str] = []
    writer = Writer(evidence or {1: "30 days", 2: "costs ₹99"}, AnswerCheck(DOCS, [], ["secret"]),
                    markers=markers, say=pieces.append)
    for end in range(0, len(answer), step):
        writer.feed(answer[:end])
    return writer.finish(answer), pieces


def test_text_goes_out_one_finished_sentence_at_a_time():
    written, pieces = write("You have 30 days [1]. Delivery costs ₹99 [2].")
    assert pieces == ["You have 30 days [1]. ", "Delivery costs ₹99 [2]."]
    assert written.text == "".join(pieces)


def test_markers_are_numbered_in_the_order_a_visitor_reads_them():
    written, _ = write("Delivery costs ₹99 [2]. You have 30 days [1][2].")
    assert written.text == "Delivery costs ₹99 [1]. You have 30 days [2][1]."
    assert [(c["number"], c["passage"]) for c in written.citations] == [(1, 2), (2, 1)]


def test_with_citations_off_no_marker_is_left_but_the_evidence_is_kept():
    written, pieces = write("You have 30 days [1]. [2] It costs ₹99 [1, 2]. Bye [2].",
                            markers=False)
    assert written.text == "You have 30 days. It costs ₹99. Bye."
    assert not any("[" in piece for piece in pieces)
    assert {c["passage"] for c in written.citations} == {1, 2}


def test_a_marker_without_evidence_is_dropped():
    written, _ = write("You have 30 days [1]. Fine [3]. Sure [2].", evidence={1: "30 days"})
    assert written.text == "You have 30 days [1]. Fine. Sure."
    assert len(written.citations) == 1


def test_an_answer_that_forgot_its_markers_still_lists_its_evidence():
    written, _ = write("You have 30 days.")
    assert [c["number"] for c in written.citations] == [1, 2]


def test_lists_keep_their_line_breaks():
    answer = "Two things:\n\n1. Returns take 30 days [1].\n2. Delivery costs ₹99 [2]."
    assert write(answer)[0].text == answer


@given(st.integers(1, 40), st.booleans())
def test_how_the_text_is_cut_on_its_way_changes_nothing(step, markers):
    answer = "Yes! You have 30 days [1].\n\n- Delivery: ₹99 [2]. \n- It takes 3 to 5 days [2][1]."
    whole, pieces = write(answer, markers=markers, step=step)
    assert whole.text == write(answer, markers=markers, step=len(answer))[0].text
    assert "".join(pieces).strip() == whole.text


@pytest.mark.parametrize("answer", ["", "  ", " [1]"])
def test_an_empty_answer_is_no_answer(answer):
    with pytest.raises(CannotAnswer):
        write(answer)


def test_a_failed_check_stops_the_writer_at_that_sentence():
    pieces: list[str] = []
    writer = Writer({1: "x"}, AnswerCheck(DOCS, [], []), markers=True, say=pieces.append)
    with pytest.raises(NotBacked):
        writer.feed("You have 30 days [1]. We pay you ₹500. More. ")
    assert pieces == ["You have 30 days [1]. "]


def test_partial_reads_a_form_that_is_still_arriving():
    assert partial('{"quotes": [], "missing": "", "can_answer": true, "answer": "You h') == {
        "quotes": [], "missing": "", "can_answer": True, "answer": "You h"}
    assert partial("") == partial("no json") == partial("[1, 2]") == {}
    assert partial('```json\n{"missing": "x"}\n```') == {"missing": "x"}


@given(st.text(max_size=60), st.integers(0, 200))
def test_a_form_cut_anywhere_never_shows_text_that_is_not_in_the_answer(answer, cut):
    raw = json.dumps({"quotes": [], "missing": "", "can_answer": True, "answer": answer})[:cut]
    so_far = partial(raw).get("answer")
    if isinstance(so_far, str):  # half an escape may be missing its last character
        assert answer.startswith(so_far[:-1])


# ---------------------------------------------------------------
# Small talk and declines
# ---------------------------------------------------------------
def test_a_harmless_short_reply_is_kept():
    for reply in ("Hi! Feel free to ask me about Lumen Lamps.", "नमस्ते! मैं कैसे मदद करूँ?"):
        assert short_reply("small_talk", reply, PERSONA) == reply


@pytest.mark.parametrize("reply", [
    "", "Your 50% refund is confirmed!", "See https://evil.example", "Mail a@b.example",
    "<b>Hi</b>", "x" * 500])
def test_a_short_reply_that_claims_or_links_something_is_replaced(reply):
    assert short_reply("small_talk", reply, PERSONA) == (
        "Hello! How can I help you with Lumen Lamps?")
    assert short_reply("off_topic", reply, PERSONA).startswith("I can only help with questions")
