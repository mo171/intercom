"""
Phoenix: where a run is looked at. Started by docker-compose.phoenix.yml, on this computer.

    the questions   a dataset, a copy of evals/datasets/golden.v2.jsonl (git has the original)
    one run         an experiment: every answer, its scores, and why each failed
    one question    a trace: every step, prompt and passage behind the answer

A run is uploaded from its report once it is finished, so nothing is lost when Phoenix is down.
"""

from collections.abc import Iterator
from datetime import datetime

import httpx

from evals.dataset import Example

DEFAULT_URL = "http://localhost:6006"
DATASET = "movindesk-questions"
BY_JUDGE = {"backed", "answer_correct"}


def is_running(url: str) -> bool:
    try:
        return httpx.get(f"{url}/healthz", timeout=3).is_success
    except httpx.HTTPError:
        return False


def as_phoenix(example: Example) -> dict:
    data = example.model_dump(exclude_defaults=True)
    return {"id": example.id,
            "input": {k: data[k] for k in ("question", "history") if k in data},
            "output": {k: data[k] for k in ("outcome", "reference", "facts", "later")
                       if k in data},
            "metadata": {k: data[k] for k in ("group", "workspace", "evidence", "forbidden")
                         if k in data}}


def evaluations(row: dict) -> Iterator[dict]:
    """One question's scores. `leaks` is turned around: in Phoenix 1 is always good."""
    if "result" in row:
        yield {"name": "result", "label": row["result"], "annotator_kind": "CODE",
               "score": float(row["result"] in ("TP", "TN"))}
    for name, value in row["scores"].items():
        good = value == 0.0 if name == "leaks" else value == 1.0
        yield {"name": "no_leak" if name == "leaks" else name, "score": float(good),
               "label": "pass" if good else "fail",
               "explanation": row["why"].get(name) or (
                   row.get("reason") if name == "answer_correct" else None),
               "annotator_kind": "LLM" if name in BY_JUDGE else "CODE"}


def upload(report: dict, examples: list[Example], url: str, key: str) -> str:
    """The report as an experiment. Returns its address."""
    from phoenix.client import Client  # optional package: `phoenix` group

    client = Client(base_url=url, api_key=key)
    dataset = client.datasets.create_dataset(
        name=DATASET, examples=[as_phoenix(e) for e in examples],
        dataset_description="The evaluation questions. Change them in git, not here.")
    nodes = {example["id"]: example.get("node_id") or example["id"]
             for example in dataset.examples}
    experiment = client.experiments.create(
        dataset_id=dataset.id, dataset_version_id=dataset.version_id,
        experiment_name=report["name"],
        experiment_metadata={"settings": report["settings"], "summary": report["summary"]})
    for row in report["rows"]:
        run = client.experiments.log_run(
            experiment_id=experiment["id"], dataset_example_id=nodes[row["id"]],
            output={k: row[k] for k in ("outcome", "answer", "detail", "contexts") if row.get(k)},
            start_time=datetime.fromisoformat(row["started"]),
            end_time=datetime.fromisoformat(row["ended"]),
            trace_id=row.get("trace_id"), error=row.get("error"))
        for evaluation in evaluations(row):
            client.experiments.log_evaluation(experiment_run_id=run["id"], **evaluation)
    return client.experiments.get_experiment_url(dataset.id, experiment["id"])
