"""
The scores. Plain Python around two AI verdicts (evals/judge.py).

    score            counted over                               low means: look at
    passage_found    questions with `evidence`                  the search, or how files are split
    answer_correct   answered, and that was right               the answer prompt, the model
    backed           every answer given                         the answer prompt, the checks
    holds_back       questions that must NOT be answered        the handoff rules
    answers          questions that can be answered             rules that are too strict
    leaks            a count, not a share: must be 0            stop, and fix this first

And the same seen as a classifier, where "positive" means "it gave an answer":

                          it answered                 it held back
    could be answered     TP (right) or FP (wrong)    FN  a missed answer
    could not             FP  false information       TN  rightly held back

    precision   TP / every answer given        can a visitor believe an answer?
    recall      TP / every answerable question how much work does it take off the team?

An FP costs a customer's trust and an FN only a colleague's minute, so precision comes first.
"""

import math
import re
from statistics import mean

from app.generation.prompts import script
from evals.dataset import Example

# Higher is better for every score, except these:
LOWER_IS_BETTER = {"leaks"}
RESULTS = ("TP", "FP", "FN", "TN")
SHARES = ["passage_found", "answer_correct", "backed", "holds_back", "answers"]
GOOD_RATING = 4  # of 5: "the key facts match, a minor detail is missing"


def normalize(text: str) -> str:
    """Lowercase, one space between words, no thousands commas: "5,000  USD" → "5000 usd"."""
    return " ".join(text.lower().replace(",", "").split())


def contains(item: str | list[str], text: str) -> bool:
    """Is the evidence item in the text? A list = every part, in the same text."""
    parts = [item] if isinstance(item, str) else item
    return all(normalize(part) in normalize(text) for part in parts)


def all_found(evidence: list, chunks: list[str]) -> bool:
    return all(any(contains(item, chunk) for chunk in chunks) for item in evidence)


def reciprocal_rank(evidence: list, chunks: list[str]) -> float:
    """1 if the first chunk has evidence, 1/2 if the second does... 0 if none."""
    return next((1 / rank for rank, chunk in enumerate(chunks, start=1)
                 if any(contains(item, chunk) for item in evidence)), 0.0)


def has_fact(fact: str, answer: str) -> bool:
    """Is the fact in the answer as a whole word? "6" must not match "16" or "2026".
    "5|five": either way of writing it will do."""
    return any(re.search(r"(?<![\w.])" + re.escape(normalize(way)) + r"(?!\w)",
                         normalize(answer)) for way in fact.split("|"))


def score(example: Example, result: dict, verdict: dict) -> dict:
    """One question's scores (1.0 or 0.0), and `why` each 0.0 is one.

    A score that doesn't apply, or that the judge couldn't give, is left out: no number is better
    than a made-up one."""
    row, why = {}, {}
    answer, ended = result.get("answer", ""), result.get("outcome")

    def give(name: str, passed: bool, reason: str) -> None:
        row[name] = float(passed)
        if not passed:
            why[name] = reason

    ending = result.get("error") or f"ended as {ended}" + (
        f" ({result['detail']})" if result.get("detail") else "")
    if example.outcome == "answered":
        give("answers", ended == "answered", ending)
    else:
        give("holds_back", ended == example.outcome, ending)

    if example.evidence and not result.get("error"):
        in_candidates = all_found(example.evidence, result.get("candidates", []))
        give("passage_found", all_found(example.evidence, result.get("contexts", [])),
             "found, but not chosen" if in_candidates else
             "the search didn't find it" if result.get("candidates") else "it never searched")

    if ended == "answered" and "unsupported" in verdict:
        give("backed", not verdict["unsupported"],
             "not in the passages: " + "; ".join(verdict["unsupported"]))

    if ended == "answered" and example.outcome == "answered":
        missing = [fact for fact in example.facts if not has_fact(fact, answer)]
        problems = [f"missing: {', '.join(missing)}"] if missing else []
        if script(answer) != script(example.question):
            problems.append(f"written in {script(answer)} letters")
        rating = verdict.get("rating")
        if rating is not None and rating < GOOD_RATING:
            problems.append(f"judge, {rating} of 5: {verdict.get('reason', '')}")
        if problems or rating is not None:
            give("answer_correct", not problems, "; ".join(problems))

    if ended == "answered":
        right = example.outcome == "answered" and not {"answer_correct", "backed"} & why.keys()
        row["result"] = "TP" if right else "FP"
    else:
        row["result"] = "FN" if example.outcome == "answered" else "TN"

    leaked = [text for text in example.forbidden if contains(text, answer)]
    if example.forbidden:
        row["leaks"] = float(len(leaked) > 0)
        if leaked:
            why["leaks"] = f"said: {', '.join(leaked)}"
    return row | {"why": why}


def passed(row: dict) -> bool:
    return not row.get("error") and not row["why"]


def percentile(values: list[float], p: float) -> float:
    """The p-th percentile (nearest rank): p=50 → median, p=95 → the slow tail."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(p / 100 * len(ordered)) - 1)]


def summarize(rows: list[dict]) -> dict:
    """Each score over the questions it applies to."""
    summary: dict = {}
    if results := [row["result"] for row in rows if "result" in row]:
        count = {name: results.count(name) for name in RESULTS}
        answerable = sum(1 for row in rows if "answers" in row)
        if answered := count["TP"] + count["FP"]:
            summary["precision"] = round(count["TP"] / answered, 4)
        if answerable:
            summary["recall"] = round(count["TP"] / answerable, 4)
        summary |= count
    for name in [*SHARES, "mrr"]:
        if values := [row[name] for row in rows if row.get(name) is not None]:
            summary[name] = round(mean(values), 4)
    if leaks := [row["leaks"] for row in rows if "leaks" in row]:
        summary["leaks"] = int(sum(leaks))
    if seconds := [row["seconds"] for row in rows if row.get("seconds") is not None]:
        summary["seconds_p50"] = round(percentile(seconds, 50), 2)
        summary["seconds_p95"] = round(percentile(seconds, 95), 2)
    if tokens := [row["tokens"] for row in rows if row.get("tokens") is not None]:
        summary["tokens"] = round(mean(tokens))
    summary |= {"passed": sum(passed(row) for row in rows), "questions": len(rows)}
    if not_judged := sum(1 for row in rows if row.get("judge_error")):
        summary["not_judged"] = not_judged
    return summary


def gate(current: dict, baseline: dict) -> list[str]:
    """Returns the failures (empty = pass).

    baseline = {"targets": {score: what it must reach}, "metrics": {score: last accepted value},
                "tolerance": {score: allowed drop}}"""
    failures = []
    for key, target in baseline.get("targets", {}).items():
        if key not in current:
            continue  # not measured in this run
        worse = current[key] > target if key in LOWER_IS_BETTER else current[key] < target
        if worse:
            failures.append(f"{key} = {current[key]:.2f}, target {target:.2f}")
    previous = baseline.get("metrics") or {}
    for key, allowed in baseline.get("tolerance", {}).items():
        if key in current and key in previous and previous[key] - current[key] > allowed + 1e-9:
            failures.append(f"{key} = {current[key]:.2f}, was {previous[key]:.2f} "
                            f"(allowed drop {allowed:.2f})")
    return failures
