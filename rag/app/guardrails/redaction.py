"""Secrets, card and ID numbers: finding them, and taking them out."""

import re
from collections.abc import Sequence

SECRET = (r"\bsk-[A-Za-z0-9_-]{16,}"                  # OpenAI-style keys
          r"|\bAIza[A-Za-z0-9_-]{30,}|\bAQ\.[A-Za-z0-9_-]{30,}"  # Google API keys
          r"|\bAKIA[0-9A-Z]{16}\b"                     # AWS access keys
          r"|\bgh[pousr]_[A-Za-z0-9]{30,}"             # GitHub tokens
          r"|\beyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]{8,}"  # JWTs, such as our passes
          r"|-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(-----END [A-Z ]*PRIVATE KEY-----|$)"
          r"|(?i:\b(password|passwd|pwd)\s*[:=]\s*\S+)")
PATTERNS = {
    "secret": re.compile(SECRET),
    "card": re.compile(r"(?<![\d-])(?:\d[ -]?){12,18}\d(?![\d-])"),
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "iban": re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b"),
    "email": re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"),
    "phone": re.compile(r"(?<!\w)\+?\d[\d ()-]{7,}\d\b"),
}


def luhn(digits: str) -> bool:
    """The check digit every payment card has: tells a card from any long number."""
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def redact(text: str, kinds: Sequence[str]) -> tuple[str, list[str]]:
    """Replace each match with [redacted <kind>]. Returns the text and the kinds found."""
    found = []
    for kind in ("secret", "card", "ssn", "iban", "email", "phone"):  # secrets first
        if kind not in kinds:
            continue

        def replace(match: re.Match, kind=kind) -> str:
            if kind == "card" and not luhn(re.sub(r"\D", "", match.group(0))):
                return match.group(0)  # a long number, not a card
            found.append(kind)
            return f"[redacted {kind}]"

        text = PATTERNS[kind].sub(replace, text)
    return text, found
