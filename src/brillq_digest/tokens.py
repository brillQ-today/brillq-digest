"""How many tokens a text takes, estimated without a tokenizer, and texts that keep to a number of them."""

from __future__ import annotations

import re
import sys
import warnings
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from itertools import accumulate

_PIECE = re.compile(r"[A-Z]?[a-z]{1,5}|[A-Z]{1,2}|\d{1,3}|[^\W\d_]|\s(?=\d)|_{1,16}|[!-/:-@\[-^`{-~]{1,3}|[^\w\s]|\n")
_LONG = 1_000_000
NAME_LENGTH, NAME_TOKENS = 60, 30  # what the name of a table, a column or a series may take


class BudgetWarning(UserWarning):
    """Even the shortest digest of the data takes more tokens than the budget."""


def count_tokens(text: str) -> int:
    """About as many tokens as a language model reads in ``text``, rather a few too many than too few.

    Tokenizers cut a text much like this pattern does: numbers into groups of three digits with a token for
    the space before them, words and punctuation into short pieces. A digest has about two characters per
    token, prose about four, so a fixed number of characters per token cannot serve both.
    """
    if len(text) > _LONG:  # its first part stands for the rest
        return round(count_tokens(text[:_LONG]) * len(text) / _LONG)
    return sum(1 for _ in _PIECE.finditer(text))


def shorten(name: object, room: float = NAME_TOKENS) -> str:
    """A name on one line, in at most ``room`` tokens. A long one keeps its beginning and its end, because the
    names in one table often differ only at the end."""
    text = " ".join(str(name).split())
    if len(text) <= NAME_LENGTH and count_tokens(text) <= room:
        return text
    for kept in range(min(len(text), NAME_LENGTH) - 3, 2, -1):
        end = kept // 3
        short = f"{text[: kept - end]}...{text[len(text) - end :]}"
        if count_tokens(short) <= room:
            return short
    return text[:1] + "..."


def call(names: Iterable[object]) -> dict[str, str]:
    """What the digest calls each of these: its name, shortened when it is long. Names that then look the same get
    their number in the table."""
    short = {str(name): shorten(name) for name in names}
    often = Counter(short.values())
    return {name: f"{text} #{number}" if often[text] > 1 else text for number, (name, text) in enumerate(short.items(), 1)}


def name_some(names: Sequence[str], room: float) -> str:
    """As many of the names as ``room`` tokens can hold, with dots for the others. Nothing when not even the first
    one fits."""
    spent = list(accumulate(count_tokens(name) + 1 for name in names))
    shown = sum(cost + 1 <= room for cost in spent)  # every name with its comma, and one more for the dots
    return ", ".join([*names[:shown], *["..."] * (shown < len(names))]) if shown else ""


def outside(beside: Mapping[str, object], comment: str, room: float) -> list[str]:
    """What the data says next to its rows and above its header, in lines of at most ``room`` tokens each."""
    lines = []
    given = [f"{shorten(name)}={shorten(value)}" for name, value in beside.items()]
    if said := name_some(given, room - 6):
        lines.append(f"Next to the rows: {said}.")
    words, dots = comment.split(), "."
    while words and count_tokens(" ".join(words)) > room - 6:
        words, dots = words[: len(words) * 3 // 4], "..."
    return [*lines, f"Above the header: {' '.join(words)}{dots}"] if words else lines


def overrun(text: str, budget: float) -> str:
    """What to say when the shortest digest takes more than the budget, and nothing when it fits."""
    needed = count_tokens(text)
    return f"the shortest digest takes about {needed} tokens, more than the budget of {budget:g}" if needed > budget else ""


def within(text: str, budget: float) -> str:
    """The text as it is, with a ``BudgetWarning`` for the caller when it takes more than the budget."""
    if problem := overrun(text, budget):
        level, frame = 1, sys._getframe(0)
        while frame.f_back is not None and frame.f_globals.get("__package__") == __package__:
            level, frame = level + 1, frame.f_back  # the line to name is the one that called the library
        warnings.warn(problem, BudgetWarning, level)
    return text
