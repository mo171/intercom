"""
Read a file in a process of its own.

A PDF or Office reader works through a file that anyone may have made. A broken or hostile one can
make it run forever, eat all the memory or crash. Here that ends one small process, and the service
goes on. That process also gets no keys: its environment has only what Python needs to start.

    parse_apart(path) ─► python -m app.ingestion.sandbox ─► JSON on stdout ─► Documents

JSON, not pickle: unpickling what a hijacked process wrote would run its code here.
"""

import base64
import json
import os
import subprocess
import sys
from functools import partial
from pathlib import Path

from langchain_core.documents import Document

from app.ingestion.loaders import parse
from app.ingestion.options import LoadOptions, Unreadable

ROOT = Path(__file__).resolve().parents[2]
TOO_SLOW = "This file took too long to read. Split it into smaller files."
DAMAGED = "This file couldn't be read. It may be damaged."
KEEP = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "LANG", "LD_LIBRARY_PATH")
PASSED_ON = ("pdf_parser", "pictures", "max_pages", "max_rows", "max_pictures")


def parse_apart(path: Path, options: LoadOptions, *, seconds: float,
                memory_mb: int) -> list[Document]:
    settings = {name: getattr(options, name) for name in PASSED_ON} | {"memory_mb": memory_mb}
    env = {k: v for k, v in os.environ.items() if k.upper() in KEEP} | {"PYTHONUTF8": "1"}
    try:
        done = subprocess.run(
            [sys.executable, "-m", "app.ingestion.sandbox", str(path), json.dumps(settings)],
            cwd=ROOT, env=env, capture_output=True, timeout=seconds, check=False)
    except subprocess.TimeoutExpired:
        raise Unreadable(TOO_SLOW) from None
    try:
        result = json.loads(done.stdout)
    except ValueError:  # it crashed, or ran out of memory
        last = done.stderr.decode(errors="replace").strip().splitlines()[-1:]
        raise Unreadable(DAMAGED) from RuntimeError(f"exit {done.returncode}: {last}")
    if "error" in result:
        raise Unreadable(result["error"])
    for text in result["notes"]:
        options.note(text)
    return [document(d) for d in result["documents"]]


def document(data: dict) -> Document:
    meta = data["metadata"]
    if "picture" in meta:
        meta["picture"] = base64.b64decode(meta["picture"])
    return Document(data["text"], metadata=meta)


def limit_memory(megabytes: int) -> None:
    """Only Linux can do this, which is what the service runs on."""
    if sys.platform == "linux":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (megabytes * 1024 * 1024,) * 2)


def main(path: str, settings: str) -> dict:
    values = json.loads(settings)
    limit_memory(values.pop("memory_mb"))
    notes: list[str] = []
    try:
        documents = parse(Path(path), LoadOptions(**values, note=notes.append))
    except Unreadable as error:
        return {"error": str(error)}
    return {"notes": notes, "documents": [
        {"text": d.page_content, "metadata": {
            k: base64.b64encode(v).decode() if isinstance(v, bytes) else v
            for k, v in d.metadata.items()}} for d in documents]}


def reader(settings):
    """`parse_apart` with the service's limits (app/config.py)."""
    return partial(parse_apart, seconds=settings.parse_timeout_seconds,
                   memory_mb=settings.parse_memory_mb)


if __name__ == "__main__":
    out = sys.stdout
    sys.stdout = sys.stderr  # a library that prints must not spoil the JSON
    json.dump(main(*sys.argv[1:3]), out)
