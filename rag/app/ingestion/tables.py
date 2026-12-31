"""
Rows and columns → Documents a model can answer from.

A small table stays in one piece and says it is complete, so "which is the cheapest?" can be
answered from it. A big one is cut between rows (chunker.py), and its pieces say they are only a
part: comparing or counting those would give a wrong answer.

A table with very long rows (whole paragraphs in its cells) is written as "column: value" lines
instead, one Document per row.
"""

import csv
import io
from collections.abc import Callable, Iterable, Iterator

from langchain_core.documents import Document

LONG_ROW = 600  # characters: longer rows are written as "column: value" lines
HEADER_SEARCH = 10  # a title and notes may come before the header row


def clean(text: str) -> str:
    """Collapse runs of spaces, tabs and newlines into single spaces."""
    return " ".join(text.split())


def markdown_table(rows: list[list[str]]) -> str:
    """Rows of cells → a Markdown table. LLMs read this far better than loose words."""
    if not rows:
        return ""
    cells = [[clean(cell).replace("|", "/") for cell in row] for row in rows]
    header, *body = cells
    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    lines += ["| " + " | ".join(row) + " |" for row in body]
    return "\n".join(lines)


def is_number(text: str) -> bool:
    return text.replace(",", "").replace(".", "", 1).strip("-+ %₹$€£").isdigit()


def table_documents(name: str, rows: Iterable[list[str]], meta: dict, *, max_rows: int,
                    note: Callable[[str], None]) -> tuple[list[Document], int]:
    """(the Documents of one table, how many data rows were read).

    `rows` is read lazily and never past the limit: a file can hold a million."""
    source: Iterator[list[str]] = ([clean(c) for c in row] for row in rows)
    before, header = [], None
    first: list[list[str]] = []
    for row in source:
        if not any(row):
            continue
        if sum(map(bool, row)) >= 2 or len(before) >= HEADER_SEARCH:
            header = row
            break
        before.append(next(filter(None, row)))
    if header is None:  # one column, or one lonely cell
        if len(before) < 2:
            return ([Document("\n".join(before), metadata={**meta, "content_type": "text"})]
                    if before else []), 0
        header, first, before = [before[0]], [[b] for b in before[1:]], []
    if sum(map(is_number, filter(None, header))) * 2 > sum(map(bool, header)):
        first, header = [header], [""] * len(header)  # numbers: this is data, not a header

    body, cut = [], False
    for row in (r for part in (first, source) for r in part):
        if not any(row):
            continue
        if len(body) >= max_rows:
            cut = True
            break
        body.append(row)
    if cut:
        note(f"Only the first {max_rows:,} rows of {name} were read.")

    width = max([len(header), *map(len, body)])
    grid = [row + [""] * (width - len(row)) for row in [header, *body]]
    used = [i for i in range(width) if any(row[i] for row in grid)]  # drop empty columns
    grid = [[row[i] for i in used] for row in grid]
    header = [cell or f"Column {n}" for n, cell in enumerate(grid[0], start=1)]
    body = grid[1:]
    title = clean(" ".join([name, *before]))
    if not body:
        return [Document(f"{title}: {', '.join(header)}",
                         metadata={**meta, "content_type": "text"})], 0

    longest = sum(len(cell) + 3 for row in body for cell in row) / len(body)
    if longest + sum(map(len, header)) > LONG_ROW:
        return [Document("\n".join(f"{col}: {val}" for col, val in zip(header, row, strict=True)
                                   if val),
                         metadata={**meta, "content_type": "text", "row": n})
                for n, row in enumerate(body, start=1)], len(body)
    return [Document(markdown_table([header, *body]), metadata={
        **meta, "content_type": "table", "caption": title, "complete": not cut})], len(body)


# ---------------------------------------------------------------
# CSV and TSV
# ---------------------------------------------------------------
def separator(text: str) -> str:
    """, ; tab or |: the one that cuts the first lines into the same number of columns.

    Excel writes ; in countries where the comma is the decimal sign."""
    lines = text.splitlines()[:30]
    if lines and lines[0].lower().startswith("sep=") and len(lines[0]) == 5:
        return lines[0][4]
    best, best_score = ",", 0.0
    for candidate in ",;\t|":
        widths = [len(row) for row in csv.reader(lines, delimiter=candidate) if row]
        if not widths:
            continue
        common = max(set(widths), key=widths.count)
        score = widths.count(common) / len(widths) * min(common, 20) if common > 1 else 0
        if score > best_score:
            best, best_score = candidate, score
    return best


def csv_rows(text: str, delimiter: str | None = None) -> Iterator[list[str]]:
    csv.field_size_limit(10 * 1024 * 1024)
    delimiter = delimiter or separator(text)
    if text[:4].lower() == "sep=":
        text = text.partition("\n")[2]
    yield from csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
