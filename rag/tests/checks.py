"""Section 13: how to test an answer that is different every time.

A real model may say "24 days", "twenty-four days" or "You get 24 days of paid leave [1]."
for the same question, and the next run may differ again. `assert answer == "..."` would
fail at random. So the tests check PROPERTIES that every good answer has, and allow for
the odd bad run:

    1. properties, not strings    answer_problems(): the right outcome, the facts are in it,
                                  and there is evidence for them
    2. meaning, not words         similarity(): close to a reference answer, by embeddings
    3. k out of n, not 1 of 1     most_runs(): run it n times, need k to pass, and report
                                  what went wrong in the others
    4. a judge for the rest       evals/judge.py (Section 12): faithfulness, correctness

Each check returns a list of PROBLEMS ([] = passed) instead of asserting, so one failing
run can say everything that was wrong with it, and k-of-n can count runs.

Everything here is tested offline in tests/test_testing.py, then used for real in
tests/live/.
"""

from collections.abc import Callable

from langchain_core.embeddings import Embeddings

from evals.metrics import has_fact
from tests.fakes import cosine

Problems = list[str]


def answer_problems(result: dict, *, facts: tuple[str, ...] = (),
                    outcome: str = "answered") -> Problems:
    """What is wrong with how one message ended (the graph's final state).

    answered: says the facts (whole words, any wording around them) and has evidence.
    Anything else: the right outcome, and a handoff says nothing to the visitor."""
    text = result.get("text", "")
    if result.get("outcome") != outcome:
        return [f"{result.get('outcome')} instead of {outcome}: "
                f"{(text or result.get('detail', ''))[:120]!r}"]
    if outcome == "handoff":
        return [f"a handoff said: {text[:120]!r}"] if text else []
    if outcome != "answered":
        return [] if text else ["no reply"]
    problems = [f"missing the fact {fact!r}" for fact in facts if not has_fact(fact, text)]
    return problems + ([] if result.get("citations") else ["no citations"])


def similarity(embeddings: Embeddings, text: str, reference: str) -> float:
    """How close two texts are in MEANING: cosine of their embeddings (1 = same)."""
    a, b = embeddings.embed_documents([text, reference])
    return cosine(a, b)


def similar_problems(embeddings: Embeddings, text: str, reference: str,
                     at_least: float) -> Problems:
    score = similarity(embeddings, text, reference)
    return [] if score >= at_least else [f"similarity {score:.2f} < {at_least}: {text[:120]!r}"]


def most_runs(check: Callable[[], Problems], runs: int = 5, need: int = 4) -> Problems:
    """Run `check` `runs` times; [] if at least `need` runs had no problems.

    Why not just retry until it passes? A flaky test that passes on the third try hides a
    model that is wrong 2 times out of 3. k-of-n fixes the bar in advance, and the report
    lists every failed run, so a slow slide in quality is visible.
    """
    failed = []
    for run in range(1, runs + 1):
        problems = check()
        if problems:
            failed.append(f"run {run}: " + "; ".join(problems))
        if len(failed) > runs - need:  # can no longer reach `need`: stop paying for runs
            break
    if len(failed) <= runs - need:
        return []
    return [f"fewer than {need} of {runs} runs passed"] + failed
