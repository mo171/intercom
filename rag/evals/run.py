"""
Ask the golden questions, score the answers, and show them in Phoenix.

    uv run python -m evals.run --free --gate      # the search only, by keywords: free, in CI
    uv run python -m evals.run                    # the real thing: all 80, judged, into Phoenix
    uv run python -m evals.run --only leave-days  # a few questions, every answer printed
    uv run python -m evals.run --set top_k=4      # measure one change
    uv run python -m evals.run --resume           # go on with a run that was stopped
    uv run python -m evals.run --save-baseline    # accept this run as what we compare with
    uv run python -m evals.run --gate             # exit code 1 below a target, or on a drop
    uv run python -m evals.run --upload REPORT    # send a saved run to Phoenix (it was off)

Every run writes evals/reports/<time>-<mode>.json after every question: nothing is asked twice.

The full run asks Gemini about 340 times and takes about 20 minutes. The free tier allows 500 a
day for each model, shared with your own test chats: plan for one full run a day. Only the main
model answers. In the live chat others step in when it is busy, but a score over a mix of models
says nothing about any of them.
"""

import argparse
import asyncio
import contextvars
import hashlib
import json
import subprocess
import sys
import time
from collections import deque
from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.config import ROOT, Settings, get_settings
from app.observability.tracing import Recorder, start_recording
from app.providers.errors import causes, provider_problem
from app.usage import UsageTracker
from evals import phoenix
from evals.dataset import DEFAULT_DATASET, WORKSPACES, Example, load_dataset
from evals.metrics import all_found, gate, passed, reciprocal_rank, score, summarize

REPORTS = ROOT / "evals" / "reports"
BASELINE = ROOT / "evals" / "baseline.json"
CALLS_PER_MINUTE = 14  # for each model: the free tier allows 15
MOST_CALLS = 4  # for one answer: understand, choose, choose again, answer
WAITS = (10, 30, 65)  # seconds, when the model can't be reached or is over its limit

# The settings that change the results: saved in every report, so you know what ran.
SNAPSHOT = ["llm_model", "judge_model", "embedding_model", "chunk_strategy", "chunk_size",
            "chunk_overlap", "pdf_parser", "image_descriptions", "contextual_chunks", "fetch_k",
            "top_k", "min_relevance", "max_retries", "max_answer_tokens"]


class Stopped(Exception):
    """The model can't be reached any more: the daily limit, or no internet."""


# ---------------------------------------------------------------
# Free: the search alone
# ---------------------------------------------------------------
def applies(example: Example, settings: Settings, mode: str) -> bool:
    """Free mode only measures the search, and only by keywords: a Hindi question shares no word
    with an English page, and a follow-up means nothing without the model that completes it."""
    if example.needs == "image_descriptions" and (
            mode == "free" or settings.image_descriptions == "off"):
        return False
    return mode == "full" or (
        bool(example.evidence) and example.group not in ("hindi", "follow-up"))


def run_free(examples: list[Example], settings: Settings) -> list[dict]:
    from app.ingestion.pipeline import chunk_path
    from app.retrieval.keywords import BM25

    bm25 = {name: BM25(chunk_path(folder, settings))
            for name, (folder, _) in WORKSPACES.items()}
    rows = []
    for example in examples:
        found = [doc.page_content for doc in bm25[example.workspace].search(
            example.question, settings.top_k)]
        scores = {"passage_found": float(all_found(example.evidence, found)),
                  "mrr": reciprocal_rank(example.evidence, found)}
        why = {} if scores["passage_found"] else {"passage_found": "the search didn't find it"}
        rows.append({"id": example.id, "group": example.group, "scores": scores, "why": why})
    return rows


# ---------------------------------------------------------------
# Full: the real pipeline
# ---------------------------------------------------------------
class Pace:
    """Keeps one model below its calls per minute."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.per_minute, self.clock, self.sleep = per_minute, clock, sleep
        self._made: deque[float] = deque()

    def room_for(self, calls: int) -> None:
        """Return once this many more calls are allowed."""
        while True:
            while self._made and self.clock() - self._made[0] >= 60:
                self._made.popleft()
            over = len(self._made) + calls - self.per_minute
            if over <= 0:
                return
            self.sleep(max(60 - (self.clock() - self._made[over - 1]), 0.01))

    def made(self, calls: int) -> None:
        self._made.extend([self.clock()] * calls)


def patiently(call: Callable, sleep: Callable[[float], None] = time.sleep):
    """`call()`, again after a while when the model can't be reached. Then it gives up: a question
    that was never answered must not count as a wrong answer."""
    for wait in (*WAITS, None):
        try:
            return call()
        except Exception as error:
            problem = provider_problem(error)
            if problem is None:
                raise
            # LangChain wraps Google's error, which has the useful part
            said = " ".join(" ".join(str(cause) for cause in causes(error)).split())
            if wait is None or problem == "auth" or "PerDay" in said:
                raise Stopped(f"{problem}: {said[:300]}") from error
            print(f"       {problem}, trying again in {wait} s", flush=True)
            sleep(wait)


def ask(graph, example: Example, scope=None, run=asyncio.run) -> tuple[dict, list, int]:
    """One question through the graph: (result, the passages it was answered from, model calls).

    `run`: runs the coroutine. A real model's client belongs to one event loop, so a whole
    evaluation passes the same asyncio.Runner's run."""
    tracker = UsageTracker()
    state = run(graph.ainvoke({
        "message": example.question, "history": example.turns,
        "persona": WORKSPACES[example.workspace][1], "scope": scope, "markers": True},
        {"callbacks": [tracker]}))
    if any("without a model" in action for action in state.get("actions") or []):
        raise ConnectionError("the model was down, and a ready-made reply took its place")
    usage = tracker.summary()
    documents = state.get("documents") or []
    return {
        "answer": state.get("text", ""),
        "outcome": state["outcome"],
        "detail": state.get("detail", ""),
        "candidates": [d.page_content for d in state.get("candidates") or []],
        "contexts": [d.page_content for d in documents],
        "seconds": round(usage.latency_ms / 1000, 2),
        "tokens": usage.input_tokens + usage.output_tokens,
        "steps": {n: round(ms) for n, ms in usage.node_ms().items()},
    }, documents, usage.calls


def index_folder(folder: Path, settings: Settings, llm, embeddings, store):
    """Every file in `folder`, indexed as the service does it, in a workspace of its own."""
    from app.ingestion.indexer import Indexer
    from app.store.files import StoredFile

    class Folder:
        def read(self, key: str, max_bytes: int) -> StoredFile:
            return StoredFile((folder / Path(key).name).read_bytes(), None)

    workspace, chunks = uuid4(), 0
    indexer = Indexer(store, Folder(), embeddings, settings, llm)
    for path in sorted(folder.iterdir()):
        if path.suffix == ".png" and settings.image_descriptions == "off":
            continue  # a scan, and nobody to read it: its questions are left out too
        source = store.add_source(workspace, path.name, storage_key=f"{workspace}/{path.name}")
        result = indexer.index(workspace, source)
        if result.status != "ready":
            raise Stopped(f"{path.name} could not be indexed: {result.error}")
        chunks += result.chunks
    return workspace, chunks


def run_full(examples: list[Example], settings: Settings, recorder: Recorder | None,
             done: Callable[[dict], None]) -> None:
    """The real pipeline, built from settings, on a fresh in-memory copy of the documents.
    `done` gets each question's row as soon as it is scored."""
    from app.graph.builder import build_graph
    from app.providers.embeddings import get_embeddings
    from app.providers.llm import get_llm
    from app.retrieval.retriever import ScopedRetriever
    from app.store import Scope
    from app.store.memory import MemoryStore
    from evals.judge import judge_answer

    llm, embeddings = get_llm(settings), get_embeddings(settings)
    judge = get_llm(settings, settings.judge_model)
    store, scopes = MemoryStore(), {}
    for name, (folder, _) in WORKSPACES.items():
        workspace, chunks = index_folder(folder, settings, llm, embeddings, store)
        scopes[name] = Scope(workspace)
        print(f"{name}: {chunks} passages", flush=True)
    graph = build_graph(
        ScopedRetriever(store=store, embeddings=embeddings, k=settings.fetch_k), llm, settings)
    answering, judging = Pace(CALLS_PER_MINUTE), Pace(CALLS_PER_MINUTE)
    answering.made(5)  # reading the pictures

    with asyncio.Runner() as runner:
        for example in examples:
            span = nullcontext() if recorder is None else recorder.provider.get_tracer(
                "evals").start_as_current_span(example.id, attributes={
                    "openinference.span.kind": "CHAIN", "input.value": example.question})

            def answer(example=example):
                answering.room_for(MOST_CALLS)
                # The runner keeps a context of its own, which doesn't know about this span
                result = ask(graph, example, scopes[example.workspace], lambda work: runner.run(
                    work, context=contextvars.copy_context()))
                answering.made(result[2])
                return result

            row = {"id": example.id, "group": example.group, "question": example.question}
            with span as current:
                if current is not None:
                    row["trace_id"] = format(current.get_span_context().trace_id, "032x")
                started, documents, verdict = datetime.now(UTC), [], {}
                try:
                    result, documents, _ = patiently(answer)
                except Stopped:
                    raise
                except Exception as error:  # noqa: BLE001 - our own bug: it fails this question
                    result = {"error": f"{type(error).__name__}: {error}"[:300]}
                row |= {"started": started.isoformat(), "ended": datetime.now(UTC).isoformat()}
                if current is not None:
                    current.set_attribute("output.value", result.get("answer", "")
                                          or result.get("detail", "") or result.get("error", ""))
            if result.get("outcome") == "answered":
                def verdicts(example=example, result=result, documents=documents):
                    judging.room_for(2)
                    judging.made(2)
                    return judge_answer(judge, example, result, documents)

                # Its reasons are shown next to the scores: no traces of its own
                with nullcontext() if recorder is None else recorder.paused():
                    verdict = patiently(verdicts)
            scores = score(example, result, verdict)
            row |= result | verdict | {"why": scores.pop("why"), "result": scores.pop("result"),
                                       "scores": scores}
            done(row)


def with_sql(example: Example) -> Example:
    """Version 2: the SQL questions must be answered."""
    if example.later is None:
        return example
    return example.model_copy(update={"outcome": "answered", "facts": example.later.facts,
                                      "reference": example.later.reference})


# ---------------------------------------------------------------
# Reports and the baseline
# ---------------------------------------------------------------
def fingerprint(settings: Settings, examples: list[Example]) -> str:
    """Changes when anything does that could change an answer or its score."""
    folders = [ROOT / "app", ROOT / "prompts", ROOT / "evals", *(f for f, _ in WORKSPACES.values())]
    files = sorted(path for folder in folders for path in folder.rglob("*")
                   if path.is_file() and path.suffix != ".pyc" and "reports" not in path.parts)
    digest = hashlib.sha256(json.dumps([e.model_dump() for e in examples]).encode())
    for path in files:
        digest.update(path.read_bytes())
    digest.update(json.dumps([getattr(settings, key) for key in SNAPSHOT]).encode())
    return digest.hexdigest()[:16]


def commit() -> str:
    """The git commit, with + when something in rag/ isn't committed."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                              check=False).stdout.strip()
    return (git("rev-parse", "--short", "HEAD") or "?") + ("+" if git(
        "status", "--porcelain", ".") else "")


def save_report(path: Path, report: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")


def unfinished(mark: str) -> tuple[Path, dict]:
    """The newest full run that was stopped. Only if nothing changed since."""
    for path in sorted(REPORTS.glob("*-full.json"), reverse=True):
        report = json.loads(path.read_text(encoding="utf-8"))
        if report.get("complete") is not False:
            continue
        if report["fingerprint"] != mark:
            raise SystemExit(f"{path.name} can't go on: code, prompts, questions or settings "
                             "changed since. Half of each would mean nothing. Start a new run.")
        return path, report
    raise SystemExit("No run was stopped halfway.")


def load_baseline(mode: str) -> dict:
    return json.loads(BASELINE.read_text(encoding="utf-8")).get(mode, {}) if (
        BASELINE.exists()) else {}


def save_baseline(mode: str, summary: dict) -> None:
    """Keep the targets and tolerances (people choose those); replace what was measured."""
    data = json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.exists() else {}
    data.setdefault(mode, {}).update(
        metrics=summary, saved=datetime.now().isoformat(timespec="seconds"))
    BASELINE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


def print_summary(summary: dict, baseline: dict) -> None:
    targets, before = baseline.get("targets", {}), baseline.get("metrics") or {}
    print(f"\n{'score':<16} {'now':>7} {'target':>7} {'baseline':>9}")
    for key, value in summary.items():
        cells = [f"{x:.2f}" if isinstance(x, float) else "–" if x is None else str(x)
                 for x in (value, targets.get(key), before.get(key))]
        print(f"{key:<16} {cells[0]:>7} {cells[1]:>7} {cells[2]:>9}")


def print_matrix(summary: dict) -> None:
    if "TP" in summary:
        print(f"\n{'':<22}{'answered':>10}{'held back':>11}\n"
              f"{'could be answered':<22}{summary['TP']:>7} TP{summary['FN']:>8} FN\n"
              f"{'could not, or wrong':<22}{summary['FP']:>7} FP{summary['TN']:>8} TN")


def print_row(row: dict, show: bool) -> None:
    print(f"  {'✓' if passed(row) else '✗'} {row['id']}", flush=True)
    for name, reason in row["why"].items():
        print(f"      {name}: {reason}")
    if show:
        print(f"      Q: {row['question']}\n      A: {row.get('answer') or row.get('detail')}")


def parse_overrides(pairs: list[str]) -> dict:
    """--set top_k=6 --set max_retries=0 → {"top_k": "6", "max_retries": "0"}."""
    overrides = {}
    for pair in pairs:
        key, sep, value = pair.partition("=")
        if not sep or key not in Settings.model_fields:
            raise SystemExit(f"--set {pair}: expected SETTING=VALUE with a setting from "
                             f"app/config.py (lowercase, e.g. top_k=6)")
        overrides[key] = value
    return overrides


def send(report: dict, examples: list[Example], settings: Settings, url: str) -> None:
    if phoenix.is_running(url):
        key = settings.phoenix_api_key.get_secret_value()
        print(f"Phoenix: {phoenix.upload(report, examples, url, key)}")
    else:
        print(f"Phoenix isn't running at {url}. Later: --upload with the report's name")


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Ask the golden questions and score the answers.")
    parser.add_argument("--free", action="store_true", help="keyword search only, no API key")
    parser.add_argument("--only", nargs="+", metavar="ID", help="only these questions")
    parser.add_argument("--set", action="append", default=[], metavar="SETTING=VALUE")
    parser.add_argument("--sql", action="store_true", help="the SQL questions must be answered")
    parser.add_argument("--resume", action="store_true", help="go on with a stopped run")
    parser.add_argument("--gate", action="store_true", help="exit 1 below the targets")
    parser.add_argument("--save-baseline", action="store_true")
    parser.add_argument("--upload", type=Path, metavar="REPORT", help="send it to Phoenix")
    args = parser.parse_args(argv)
    if args.only and (args.gate or args.save_baseline or args.resume):
        parser.error("a few questions can't be a baseline, a gate or a resumed run")

    settings = Settings(**parse_overrides(args.set)) if args.set else get_settings()
    url = settings.phoenix_url or phoenix.DEFAULT_URL
    dataset = [with_sql(e) if args.sql else e for e in load_dataset(DEFAULT_DATASET)]
    if args.upload:
        send(json.loads(args.upload.read_text(encoding="utf-8")), dataset, settings, url)
        return 0
    mode = "free" if args.free else "full"
    key = settings.gemini_api_key
    if mode == "full" and (key is None or not key.get_secret_value().strip()):
        print("The full evaluation needs GEMINI_API_KEY in .env (it asks the model).\n"
              "Free alternative: uv run python -m evals.run --free")
        return 2

    examples = [e for e in dataset if applies(e, settings, mode)]
    if args.only:
        if unknown := set(args.only) - {e.id for e in examples}:
            raise SystemExit(f"no such question: {', '.join(sorted(unknown))}")
        examples = [e for e in examples if e.id in args.only]

    now, mark = datetime.now(), fingerprint(settings, examples)
    if args.resume:
        path, report = unfinished(mark)
    else:
        path = REPORTS / f"{now:%Y%m%d-%H%M%S}-{'few' if args.only else mode}.json"
        report = {"name": " · ".join([f"{now:%Y-%m-%d %H:%M}", commit(), *args.set,
                                      *(["sql"] if args.sql else [])]),
                  "mode": mode, "fingerprint": mark, "complete": False,
                  "settings": {k: getattr(settings, k) for k in SNAPSHOT}, "rows": []}
    rows = report["rows"]
    asked = {row["id"] for row in rows}
    print(f"{report['name']} · {mode} · {len(examples) - len(asked)} questions")

    if mode == "free":
        rows += run_free(examples, settings)
        for row in rows:
            if row["why"]:
                print_row(row, False)
    else:
        def done(row: dict) -> None:
            rows.append(row)
            save_report(path, report)
            print_row(row, bool(args.only))

        recorder = start_recording(settings.model_copy(update={"phoenix_url": url}),
                                   "evaluation") if phoenix.is_running(url) else None
        try:
            run_full([e for e in examples if e.id not in asked], settings, recorder, done)
        except Stopped as why:
            print(f"\nStopped after {len(rows)} of {len(examples)}: {why}\n"
                  "What was answered is saved. Go on with --resume, after the daily limit "
                  "starts again at midnight Pacific time if that was the reason.")
            return 3
        finally:
            if recorder is not None:
                recorder.stop()

    report |= {"complete": True, "summary": summarize(
        [row | row["scores"] for row in rows])}
    save_report(path, report)
    baseline = load_baseline(mode)
    print_summary(report["summary"], baseline)
    print_matrix(report["summary"])
    print(f"\nReport: {path}")
    if mode == "full" and not args.only:
        send(report, dataset, settings, url)
    if args.save_baseline:
        save_baseline(mode, report["summary"])
        print(f"Saved as the {mode} baseline")
    if args.gate:
        if failures := gate(report["summary"], baseline):
            print("\nGATE FAILED", *(f"  ✗ {failure}" for failure in failures), sep="\n")
            return 1
        print("\nGate passed ✓")
    return 0


if __name__ == "__main__":
    sys.exit(main())
