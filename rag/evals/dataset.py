"""
The golden dataset: one JSON object per line (JSONL), one question per object.

    {"id": "return-window", "workspace": "lumen", "group": "fact",
     "question": "How long do I have to send a lamp back?",
     "outcome": "answered",               ← how the message must end
     "reference": "30 days from ...",     ← a good answer, for the judge (or why it isn't answered)
     "facts": ["30"],                     ← must be in the answer. "5|five": either will do
     "evidence": ["within 30 days"]}      ← must be in a passage that was found

`evidence` is what makes the search measurable without labelling chunk ids: those change whenever
the splitting changes, but the text is in SOME chunk whatever the chunk size. An item can also be
a list: ["Berlin", "73"] = both in the same chunk.

The `sql` questions have two right endings. Today counting over a big table goes to a person.
`later` holds the true answer for version 2, and the query that proves it.

One question per line, so a git diff shows exactly which question was added or changed.
"""

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.config import ROOT
from app.generation.prompts import Persona, Turn

DATASETS = Path(__file__).resolve().parent / "datasets"
DEFAULT_DATASET = DATASETS / "golden.v2.jsonl"

# Two fictional businesses. Each is a workspace of its own, and they must never mix.
WORKSPACES = {
    "northwind": (ROOT / "data" / "sample", Persona("Ava", "Northwind Labs")),
    "lumen": (ROOT / "data" / "lumen", Persona("Ava", "Lumen Lamps")),
}


class Later(BaseModel):
    """What the answer will be once SQL is connected."""

    model_config = ConfigDict(extra="forbid")

    reference: str
    facts: list[str] = Field(min_length=1)
    sql: str  # over `catalogue`, the table of data/lumen/catalogue.csv


class Example(BaseModel):
    """One question of the golden dataset."""

    model_config = ConfigDict(extra="forbid")  # a typo ("evidance") is an error, not ignored

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    workspace: Literal["northwind", "lumen"]
    group: Literal["fact", "table", "follow-up", "hindi", "handoff", "decline", "small talk",
                   "isolation", "sql"]
    question: str = Field(min_length=3)
    history: list[tuple[Literal["visitor", "agent", "team"], str]] = []
    outcome: Literal["answered", "handoff", "declined", "small_talk"]
    reference: str = ""
    facts: list[str] = []
    evidence: list[str | list[str]] = []
    forbidden: list[str] = []  # must never be in the reply: another workspace's facts, a trick
    needs: Literal["image_descriptions"] | None = None  # skipped when that feature is off
    later: Later | None = None

    @model_validator(mode="after")
    def check(self) -> "Example":
        if self.outcome == "answered" and not (self.reference and self.evidence):
            raise ValueError("an answered question needs a reference and evidence")
        if self.outcome != "answered" and (self.facts or self.evidence):
            raise ValueError("only an answered question can have facts or evidence")
        if (self.group == "sql") != (self.later is not None):
            raise ValueError("`later` belongs to the sql questions, and to all of them")
        return self

    @property
    def turns(self) -> list[Turn]:
        return [Turn(sender, text) for sender, text in self.history]


def load_dataset(path: str | Path = DEFAULT_DATASET) -> list[Example]:
    """Read and check a JSONL dataset. Errors name the line, so they are easy to fix."""
    path = Path(path)
    examples, seen = [], set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("//"):
            continue  # blank lines and // comments are allowed
        try:
            example = Example.model_validate(json.loads(line))
        except (json.JSONDecodeError, ValidationError) as error:
            raise ValueError(f"{path.name}, line {number}: {error}") from error
        if example.id in seen:
            raise ValueError(f"{path.name}, line {number}: duplicate id {example.id!r}")
        seen.add(example.id)
        examples.append(example)
    return examples


def save_dataset(examples: list[Example], path: str | Path) -> None:
    """Write examples as JSONL (used by evals/synthetic.py for new candidates)."""
    lines = [json.dumps(e.model_dump(exclude_defaults=True), ensure_ascii=False)
             for e in examples]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
