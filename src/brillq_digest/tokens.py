"""How many tokens a text takes, estimated without a tokenizer."""

from __future__ import annotations

import re
from collections.abc import Sequence
from itertools import accumulate

_PIECE = re.compile(r"[A-Z]?[a-z]{1,5}|[A-Z]{1,3}|\d{1,3}|[^\W\d_]|\s(?=\d)|[^\w\s]{1,3}|\n")
_LONG = 1_000_000


def count_tokens(text: str) -> int:
    """About as many tokens as a language model reads in ``text``, rather a few too many than too few.

    Tokenizers cut a text much like this pattern does: numbers into groups of three digits with a token for
    the space before them, words and punctuation into short pieces. A digest has about two characters per
    token, prose about four, so a fixed number of characters per token cannot serve both.
    """
    if len(text) > _LONG:  # its first part stands for the rest
        return round(count_tokens(text[:_LONG]) * len(text) / _LONG)
    return sum(1 for _ in _PIECE.finditer(text))


def name_some(names: Sequence[str], room: float) -> str:
    """As many of the names as ``room`` tokens can hold, at least one, with dots for the others."""
    spent = accumulate(count_tokens(name) + 1 for name in names)
    shown = [name for name, cost in zip(names, spent) if cost <= room] or list(names[:1])
    return ", ".join(shown) + (", ..." if len(shown) < len(names) else "")
