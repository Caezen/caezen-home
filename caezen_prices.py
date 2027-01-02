"""API list prices per model, used to weight tokens into a share of a subscription's allowance.

USD per 1M tokens, Anthropic first-party list prices, cached 2027-01-02. Anthropic does not publish how a
subscription weights models, so these are an estimate: each model's tokens are weighted by what the API charges.
A model id that matches no row, a newer point release included, falls back by family word and is flagged estimated.
Haiku 5.5 charges more for a request whose prompt is over 100K tokens, so usage_key marks those as they are read.
"""
import re

PRICES = {
    "fable-5-2": {"in": 8, "out": 40, "cw": 10, "cr": 0.20},
    "fable-5-1": {"in": 10, "out": 50, "cw": 12.5, "cr": 0.25},
    "fable-5": {"in": 10, "out": 50, "cw": 12.5, "cr": 1.00},
    "opus-5-6": {"in": 4, "out": 20, "cw": 5, "cr": 0.20},
    "opus-5-5": {"in": 4, "out": 20, "cw": 5, "cr": 0.20},
    "opus-5": {"in": 5, "out": 25, "cw": 6.25, "cr": 0.50},
    "sonnet-5-6": {"in": 2, "out": 10, "cw": 2.5, "cr": 0.10},
    "sonnet-5-5": {"in": 2, "out": 10, "cw": 2.5, "cr": 0.10},
    "sonnet-5": {"in": 2, "out": 10, "cw": 2.5, "cr": 0.20},
    "sonnet-4": {"in": 3, "out": 15, "cw": 3.75, "cr": 0.30},
    "haiku-5-5": {"in": 0.10, "out": 0.50, "cw": 0.125, "cr": 0.01},
    "haiku-5-5-long": {"in": 0.50, "out": 2.50, "cw": 0.625, "cr": 0.05},
    "haiku": {"in": 1, "out": 5, "cw": 1.25, "cr": 0.10},
}
# id prefix -> row. The longest prefix that matches the id's version wins.
PREFIX_ROWS = {
    "claude-fable-5-2": "fable-5-2", "claude-mythos-5-2": "fable-5-2",
    "claude-fable-5-1": "fable-5-1", "claude-mythos-5-1": "fable-5-1",
    "claude-fable-5": "fable-5", "claude-mythos-5": "fable-5",
    "claude-opus-5-6": "opus-5-6",
    "claude-opus-5-5": "opus-5-5",
    "claude-opus-5": "opus-5", "claude-opus-4": "opus-5",
    "claude-sonnet-5-6": "sonnet-5-6",
    "claude-sonnet-5-5": "sonnet-5-5",
    "claude-sonnet-5": "sonnet-5",
    "claude-sonnet-4": "sonnet-4",
    "claude-haiku-5-5": "haiku-5-5",
    "claude-haiku-4": "haiku", "claude-haiku-3": "haiku",
}
# previous generations: these prefixes cover every minor version after them. Any other prefix is one release.
ANY_MINOR = {"claude-opus-4", "claude-sonnet-4", "claude-haiku-4", "claude-haiku-3"}
# family word -> row used when no prefix matches
FAMILY_ROWS = {"fable": "fable-5-2", "mythos": "fable-5-2", "opus": "opus-5-6",
               "sonnet": "sonnet-5-6", "haiku": "haiku-5-5"}
# rows that charge more for a long prompt: row -> the row for a request over LONG_PROMPT_TOKENS
LONG_ROWS = {"haiku-5-5": "haiku-5-5-long"}
LONG_PROMPT_TOKENS = 100_000
LONG_MARK = "[over-100k]"  # added to a model id by usage_key
_FAMILY = re.compile(r"\b(fable|mythos|opus|sonnet|haiku)\b")
_BY_LENGTH = sorted(PREFIX_ROWS, key=len, reverse=True)
_MINOR = re.compile(r"-\d{1,2}(?!\d)")  # a minor version; a date has eight digits


def _matches(model: str, prefix: str) -> bool:
    """True when prefix is the whole id, or is followed by a dash or a bracket suffix (a date, [1m]). A minor version
    after the prefix matches only a previous generation's prefix."""
    if model != prefix and not model.startswith((prefix + "-", prefix + "[")):
        return False
    return prefix in ANY_MINOR or not _MINOR.match(model, len(prefix))


def _row(model: str) -> tuple:
    """(row name, estimated) for the id, before any long-prompt tier."""
    for prefix in _BY_LENGTH:
        if _matches(model, prefix):
            return PREFIX_ROWS[prefix], False
    family = _FAMILY.search(model.lower())
    return FAMILY_ROWS[family.group(1)] if family else "sonnet-5-6", True  # no family word at all: priced as Sonnet


def price_for(model: str) -> tuple:
    """(prices dict, estimated). estimated is True when the id matched no row and a family fallback was used."""
    row, estimated = _row(model.removesuffix(LONG_MARK))
    if model.endswith(LONG_MARK):
        row = LONG_ROWS.get(row, row)
    return PRICES[row], estimated


def usage_key(model: str, prompt_tokens: int) -> str:
    """The id to count one request's tokens under. The tier goes by each request's own prompt (input, cache write and
    cache read together), so it has to be marked before requests are added up."""
    long = prompt_tokens > LONG_PROMPT_TOKENS and _row(model)[0] in LONG_ROWS
    return model + LONG_MARK if long else model


def weighted_value(model: str, inp: int, out: int, cache_write: int, cache_read: int) -> float:
    """Tokens weighted by API price: sum of tokens x USD per 1M tokens, divided by a million. USD-equivalent."""
    prices, _ = price_for(model)
    return (inp * prices["in"] + out * prices["out"] + cache_write * prices["cw"] + cache_read * prices["cr"]) / 1_000_000


def cheapest_row() -> tuple:
    """(row name, prices) of the row with the lowest list price per token (input plus output). The local AI savings
    estimate uses it, so it never over-claims: the work is priced at the least a Claude model could have charged."""
    usable = {n: p for n, p in PRICES.items() if p["in"] > 0 and p["out"] > 0}
    name = min(usable, key=lambda n: PRICES[n]["in"] + PRICES[n]["out"])
    return name, usable[name]
