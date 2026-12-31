"""
Section 15: what a model call costs. Prices are per MILLION tokens, in USD.

    cost = input_tokens × input + cached_tokens × cached + output_tokens × output   (÷ 1M)

Prices change: check https://ai.google.dev/gemini-api/docs/pricing
and override any of them in .env without touching the code:

    MODEL_PRICES={"gemini-3.1-flash-lite": [0.25, 0.025, 1.50]}       # input, cached input, output

Cached input: the provider reuses a prompt PREFIX it has seen in the last minutes and bills it
at a discount, automatically. So put what never changes (the system prompt, the rules) first,
and what changes (passages, the question) last.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Price:
    input: float  # per 1M input tokens
    cached: float  # per 1M input tokens read from the provider's prompt cache
    output: float  # per 1M output tokens

    def cost(self, input_tokens: int, output_tokens: int, cached_tokens: int = 0) -> float:
        fresh = max(input_tokens - cached_tokens, 0)
        return (fresh * self.input + cached_tokens * self.cached
                + output_tokens * self.output) / 1_000_000


# Paid prices, checked December 31, 2026. On the free tier the bill is $0: the ledger then
# shows what the same traffic would cost. A versioned name matches its prefix.
PRICES: dict[str, Price] = {
    "gemini-3.1-flash-lite": Price(0.25, 0.025, 1.50),
    "gemini-3.5-flash-lite": Price(0.30, 0.03, 2.50),
    "gemini-embedding-2": Price(0.20, 0.20, 0.0),
}


def price_table(overrides: dict[str, list[float]] | None = None) -> dict[str, Price]:
    """The built-in prices, with MODEL_PRICES from the settings on top."""
    table = dict(PRICES)
    for model, (inp, cached, out) in (overrides or {}).items():
        table[model] = Price(inp, cached, out)
    return table


def price_of(model: str, table: dict[str, Price] | None = None) -> Price | None:
    """The price of `model`: an exact match, else the LONGEST matching prefix
    ("gemini-3.1-flash-lite-001" → gemini-3.1-flash-lite). None: unknown model."""
    table = table or PRICES
    if model in table:
        return table[model]
    matches = [name for name in table if model.startswith(name)]
    return table[max(matches, key=len)] if matches else None
