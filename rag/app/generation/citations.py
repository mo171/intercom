"""
Check the model's citations against the passages it was given.

A citation is a claim: "this quote comes from passage 2". The claim is cheap to check:
passage 2 must exist, and the quote must really be in it. The model quotes BEFORE it answers, so
this check runs before a visitor sees a word.
"""

import re


def normalise(text: str) -> str:
    """Compare text loosely: case, spacing, Markdown and quote marks don't count."""
    text = re.sub(r"[*_`\"“”‘’']", "", text.lower()).replace("|", " ")
    return re.sub(r"\s+", " ", text).strip(" .")


def quote_in(quote: str, passage: str) -> bool:
    """Is the quote in the passage? "A … B" (words left out) counts if A and B both are."""
    parts = [part for p in re.split(r"\.\.\.|…", quote) if (part := normalise(p))]
    text = normalise(passage)
    return bool(parts) and all(part in text for part in parts)
