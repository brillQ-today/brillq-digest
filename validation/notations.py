"""The numbers of public tables, written as people write them in nineteen places of Europe, and read by brillQ Digest.

The rules come from the Unicode CLDR by way of Babel: which mark stands before the decimals, what stands between
thousands, and where the sign of the currency or of the percentage goes. A hash of its name makes every column one of
plain numbers, of amounts in euros or of percentages.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterator
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import NamedTuple

import pandas as pd
from babel import Locale
from babel.numbers import format_currency, format_decimal, format_percent

from brillq_digest import profile_table

PLACES = ("cs", "de", "de_AT", "de_CH", "de_LI", "en_GB", "en_IE", "eu", "fr", "fr_CH", "hu", "is", "it", "it_CH", "nl", "pl", "rm", "ro", "tr")
ROWS = 60  # of a table are enough to see how its numbers are written
FIGURES = ("min", "p25", "median", "p75", "max", "mean", "std")


class Reading(NamedTuple):
    """One column in one notation."""

    table: str
    column: str
    place: str
    right: bool
    told: bool  # that the scale of the column is unclear
    right_with_the_mark: bool  # when the user says which mark stands before the decimals


def numbers(path: Path) -> dict[str, tuple[list[Decimal | None], int]]:
    """The columns of a file that hold nothing but plain numbers, each with the most decimals that it writes."""
    frame = pd.read_csv(path, sep="\t" if path.suffix == ".tsv" else ",", dtype=str, nrows=ROWS, skipinitialspace=True, comment="#")
    found = {}
    for number, name in enumerate(frame.columns):
        cells = [cell.strip() if isinstance(cell, str) else None for cell in frame.iloc[:, number]]
        try:
            read = [None if cell is None else Decimal(cell) for cell in cells]
        except InvalidOperation:
            continue
        there = [value for value in read if value is not None]
        if len(there) < 5 or not all(value.is_finite() and abs(value) < 10**12 for value in there) or any("e" in cell.lower() for cell in cells if cell):
            continue
        decimals = max(0, *(-int(value.as_tuple().exponent) for value in there))
        if decimals <= 6:
            found[f"{number} {name}"] = (read, decimals)
    return found


def rules(code: str) -> Locale:
    """The rules of a place. Babel takes a straight apostrophe between thousands for a quotation mark in its patterns and
    drops it, so the curved one stands there, which Switzerland writes as well."""
    place = Locale.parse(code)
    symbols = place.number_symbols["latn"]
    if symbols["group"] == "'":
        symbols["group"] = "\u2019"
    return place


def written(value: Decimal | None, decimals: int, place: Locale, form: str) -> str:
    if value is None:
        return ""
    if form == "euro":
        return str(format_currency(value, "EUR", locale=place))
    plain, percent = place.decimal_formats[None].pattern, place.percent_formats[None].pattern
    digits = plain.split(";")[0].split(".")[0] + ("." + "0" * decimals if decimals else "")
    if form == "percent":
        whole = percent.split(";")[0]
        return str(format_percent(value / 100, format=whole.replace("#,##0", digits), locale=place, decimal_quantization=False))
    return str(format_decimal(value, format=digits, locale=place))


def readings(name: str, path: Path) -> Iterator[Reading]:
    columns = numbers(path)
    if not columns:
        return
    form = {c: ("plain", "plain", "euro", "percent")[int(hashlib.sha256(f"{name}/{c}".encode()).hexdigest(), 16) % 4] for c in columns}
    true = {c: [None if v is None else float(round(v, 2) if form[c] == "euro" else v) for v in values] for c, (values, _) in columns.items()}
    wanted = {column["name"]: column for column in profile_table(true)["columns"]}
    for code in PLACES:
        place = rules(code)
        table = {c: [written(v, decimals, place, form[c]) for v in values] for c, (values, decimals) in columns.items()}
        alone, helped = ({column["name"]: column for column in profile_table(table, decimal=mark)["columns"]}
                         for mark in (None, place.number_symbols["latn"]["decimal"]))

        def same(read: dict[str, dict[str, object]], column: str) -> bool:
            return read[column]["kind"] == "numeric" and all(
                math.isclose(float(str(read[column][figure])), float(str(wanted[column][figure])), rel_tol=1e-9, abs_tol=1e-9) for figure in FIGURES)

        for column in columns:
            if wanted[column]["kind"] == "numeric":
                yield Reading(name, column, code, same(alone, column), bool(alone[column].get("unclear")), same(helped, column))
