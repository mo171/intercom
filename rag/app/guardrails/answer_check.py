"""
The answer check. Every sentence passes it BEFORE a visitor sees it; one that doesn't pass ends
the answer, and a person takes over.

    sentence ─► secrets? ─► pictures or HTML? ─► links, emails and numbers: all in a passage?

Why check what our own model wrote? Its input can't be fully trusted (a visitor's message, an
uploaded document), so its output can't either:

    a made-up price or date      its number is in no passage
    a made-up or planted link    it is in no passage
    an injected picture          ![](https://attacker.example/?q=<the conversation>) would send
                                 data the moment a browser shows it
    a password in a document     it never belongs in a public chat

Plain Python: free, instant, and the same every run.
"""

import re
from collections.abc import Iterable, Sequence
from decimal import Decimal, InvalidOperation

from langchain_core.documents import Document

from app.guardrails.redaction import redact


class NotBacked(Exception):
    """The sentence says something the passages don't, or something no answer may contain."""


IMAGE = re.compile(r"!\[[^\]]*\]\s*[(\[]")
HTML = re.compile(r"<\s*/?\s*[a-z][^>]*>?", re.IGNORECASE)
URL = re.compile(r"\b(?:https?://|www\.)[^\s<>()\[\]\"'*`]+", re.IGNORECASE)
# [text](target): only web and mail addresses, never javascript: or data:
LINK = re.compile(r"\[[^\]]*\]\(\s*<?([^)\s>]*)")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")

# In an answer: a number that starts on its own ("10am" does, the code S1042 doesn't)
NUMBER = re.compile(r"(?<![\w.,])\d[\d,]*(?:\.\d+)?")
# In a passage: any digits, so "10am" and "S1042" back "10 am" and "1042"
DIGITS = re.compile(r"\d[\d,]*(?:\.\d+)?")
THOUSANDS = re.compile(r"\d{1,3}(,\d{2,3})+(\.\d+)?")
LIST_MARKER = re.compile(r"^(\s*[*_]*)\d+[.)](?=[\s*_]|$)", re.MULTILINE)
STEP = re.compile(r"\bstep\s+\d+\b", re.IGNORECASE)

WORDS = {word: number for number, word in enumerate([
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
    "nineteen", "twenty"])} | {
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
    "ninety": 90, "hundred": 100}
WORD = re.compile(rf"\b({'|'.join(WORDS)})(?:[ -]({'|'.join(list(WORDS)[1:10])}))?\b",
                  re.IGNORECASE)


def plain(number: str) -> str:
    """"1,299.00" → "1299". Digits of other scripts count too."""
    try:
        value = Decimal(number.replace(",", "").rstrip("."))
    except InvalidOperation:
        return number
    return format(value.normalize(), "f")


def numbers_known(text: str) -> set[str]:
    """Every number a passage states, in digits or in English words."""
    found = set()
    for number in DIGITS.findall(text):
        found.add(plain(number))
        if not THOUSANDS.fullmatch(number):  # "10,20,30" is a list, "1,299" is one number
            found |= {plain(piece) for piece in number.split(",") if piece}
    for tens, unit in WORD.findall(text):
        found.add(str(WORDS[tens.lower()]))
        if unit and 20 <= WORDS[tens.lower()] < 100:
            found.add(str(WORDS[tens.lower()] + WORDS[unit.lower()]))
    return found


def address(url: str) -> str:
    return re.sub(r"^(https?://)?(www\.)?", "", url.lower()).rstrip("/.,;:!?")


class AnswerCheck:
    def __init__(self, documents: Sequence[Document], asked: Iterable[str],
                 redact_kinds: Sequence[str]):
        passages = "\n".join(d.page_content for d in documents)
        # A number the visitor used may be repeated ("Yes, for 3 nights...")
        self.numbers = numbers_known(passages + "\n" + "\n".join(asked))
        self.urls = {address(u) for u in URL.findall(passages)}
        self.emails = {e.lower() for e in EMAIL.findall(passages)}
        self.kinds = list(redact_kinds)

    def sentence(self, text: str, *, starts_line: bool = True) -> None:
        """Raises NotBacked, with a reason for our team, when the sentence may not be shown."""
        if found := redact(text, self.kinds)[1]:
            raise NotBacked(f"the answer contained a {found[0]}")
        if IMAGE.search(text) or HTML.search(text):
            raise NotBacked("the answer contained a picture or HTML")
        for target in LINK.findall(text):
            if not (address(target) in self.urls
                    or target.lower().removeprefix("mailto:") in self.emails):
                raise NotBacked("a link that is in no passage")
        if any(address(u) not in self.urls for u in URL.findall(text)):
            raise NotBacked("a link that is in no passage")
        if any(e.lower() not in self.emails for e in EMAIL.findall(text)):
            raise NotBacked("an email address that is in no passage")
        rest = EMAIL.sub(" ", URL.sub(" ", text))
        if starts_line:
            rest = LIST_MARKER.sub(r"\1", rest)
        rest = STEP.sub(" ", rest)
        unknown = [n for n in NUMBER.findall(rest) if plain(n) not in self.numbers]
        if unknown:
            raise NotBacked(f"a number that is in no passage: {', '.join(unknown[:3])}")
