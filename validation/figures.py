"""Read every figure in the text of a digest and compute it again from the data with pandas, NumPy, SciPy and
statsmodels. Nothing here uses the library: only its printed text and the data it was given.

A line is read from left to right and must be used up, so that no part of it can be skipped unnoticed.
A number agrees when it is the computed one with four significant digits, which is what the library prints;
a count only when it is equal; a percentage when it is within half a unit of its last digit. The examples of
the values in a column of long texts are no figures and are skipped.
"""

from __future__ import annotations

import itertools
import math
import re
import warnings
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import signal, stats
from statsmodels.tsa.stattools import acf

NUMBER = r"-?(?:\d+(?:\.\d+)?(?:e[+-]?\d+)?[kMBT]?|inf)"
SCALE = {"k": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}
SHARE = r"<1%|>99%|\d+%"
MOMENT = r"\d{4}-\d\d-\d\d(?: \d\d:\d\d(?::\d\d(?:\.\d+)?)?)?"
AT = rf"(?:#\d+|{MOMENT})"
SECONDS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800, "month": 2629746, "year": 31556952}


@dataclass
class Figure:
    kind: str
    printed: str
    expected: str
    agrees: bool
    where: str


class Reader:
    """Collects the figures of one digest while its lines are read from left to right."""

    def __init__(self, where: str) -> None:
        self.where, self.found = where, list[Figure]()
        self.line, self.at = "", 0

    def start(self, line: str) -> None:
        self.line, self.at = line, 0

    def take(self, pattern: str) -> re.Match[str] | None:
        match = re.compile(pattern).match(self.line, self.at)
        if match:
            self.at = match.end()
        return match

    def need(self, pattern: str) -> re.Match[str]:
        match = self.take(pattern)
        if match is None:
            raise ValueError(f"{self.where}: cannot read {self.line[self.at:self.at + 80]!r} as {pattern!r}")
        return match

    def end(self) -> None:
        if self.at != len(self.line):
            raise ValueError(f"{self.where}: left over {self.line[self.at:self.at + 80]!r}")

    def note(self, kind: str, printed: str, expected: object, agrees: bool) -> None:
        self.found.append(Figure(kind, printed, str(expected), bool(agrees), self.where))

    def number(self, kind: str, printed: str, expected: float, size: float = 0.0) -> None:
        """``size``: the largest value that went into it; differences of 1e-12 of that are rounding noise."""
        self.note(kind, printed, f"{expected:.7g}", same(printed, expected, size))

    def count(self, kind: str, printed: str, expected: int) -> None:
        self.note(kind, printed, expected, int(printed.replace(",", "")) == expected)

    def share(self, kind: str, printed: str, expected: float) -> None:
        if printed == "<1%":
            agrees = 0 < expected < 0.01
        elif printed == ">99%":
            agrees = 0.99 < expected < 1
        else:
            agrees = abs(float(printed[:-1]) - 100 * expected) <= 0.5 + 1e-9
            agrees = agrees and (printed != "0%" or expected == 0) and (printed != "100%" or expected == 1)
        self.note(kind, printed, f"{expected:.3%}", agrees)


def read(text: str) -> float:
    if text.endswith("inf"):
        return -math.inf if text[0] == "-" else math.inf
    return float(text[:-1]) * SCALE[text[-1]] if text[-1] in SCALE else float(text)


def same(printed: str, expected: float, size: float = 0.0) -> bool:
    noise = 1e-12 * size
    if not math.isfinite(expected):
        return read(printed) == expected
    if expected == 0:
        return abs(read(printed)) <= noise
    unit = 10.0 ** (math.floor(math.log10(abs(expected))) - 3)
    return abs(read(printed) - expected) <= 0.5 * unit * (1 + 1e-6) + noise


def short(value: Any) -> str:
    """Texts in cells appear on one line and are cut after 60 characters."""
    text = " ".join(str(value).split())
    return text if len(text) <= 60 else text[:57] + "..."


def called(r: Reader, name: str) -> str:
    """Read what the text calls a column: its name, or the two ends of a long one with dots between them. Names
    that look the same when they are short have their number behind them."""
    whole = " ".join(name.split())
    if r.take(re.escape(whole) + r"(?= \()"):
        return whole
    match = r.need(r"(.+?)\.\.\.(.*?)(?: #\d+)?(?= \((?:empty|integer|numeric|category|date/time|yes/no|identifier|text)\b)")
    if not (whole.startswith(match[1]) and whole.endswith(match[2]) and len(whole) > len(match[1] + match[2])):
        raise ValueError(f"{r.where}: {match[0]!r} is not short for {whole!r}")
    return match[0]


# --- tables ----------------------------------------------------------------------------------------------

class Sheet:
    """A CSV file as pandas reads it: once as text, and once with the types and missing values pandas finds."""

    def __init__(self, path: Path) -> None:
        separator = "\t" if path.suffix == ".tsv" else ","
        options: dict[str, Any] = {"sep": separator, "skipinitialspace": True, "encoding": "utf-8", "low_memory": False}
        try:
            self.raw = pd.read_csv(path, dtype=str, keep_default_na=False, **options)
        except pd.errors.ParserError:  # pandas has to be told about lines of comment above the header
            with open(path, encoding="utf-8") as file:
                options["skiprows"] = sum(1 for _ in itertools.takewhile(lambda line: line.startswith("#"), file))
            self.raw = pd.read_csv(path, dtype=str, keep_default_na=False, **options)
        self.typed = pd.read_csv(path, **options)
        header = pd.read_csv(path, dtype=str, keep_default_na=False, header=None, nrows=1, **options).iloc[0]
        given = [str(h).strip() or f"column_{i + 1}" for i, h in enumerate(header)]
        self.names = [f"{name}_{given[:i].count(name) + 1}" if name in given[:i] else name for i, name in enumerate(given)]
        self.called: dict[int, str] = {}  # what the text calls each column, read from its lines about the columns
        self.units: dict[int, str] = {}  # and the unit that it names
        self.rows = len(self.raw)

    def missing(self, i: int) -> np.ndarray[Any, Any]:
        return np.asarray(self.typed.iloc[:, i].isna().to_numpy(bool))

    def texts(self, i: int) -> pd.Series[str]:
        return self.raw.iloc[:, i][~self.missing(i)]

    def aligned(self, i: int) -> np.ndarray[Any, Any]:
        """The column as numbers, NaN where there is none."""
        column = self.typed.iloc[:, i]
        if pd.api.types.is_bool_dtype(column) or not pd.api.types.is_numeric_dtype(column):
            text = column.astype("string").str.strip().str.replace(r"[\u2212\u2013]", "-", regex=True)
            if unit := self.units.get(i):
                text = text.str.replace(re.escape(unit.removesuffix("s")) + "s?", "", regex=True, n=1).str.strip()
            column = pd.to_numeric(text.str.replace(r"^([+-])\s+", r"\1", regex=True).str.replace(",", ""), errors="coerce")
        return np.asarray(column.astype("Float64").to_numpy(float, na_value=np.nan))


def table_figures(path: Path, text: str, where: str) -> list[Figure]:
    """Every figure in the digest of a file that was made with a budget large enough for all columns."""
    sheet, reader = Sheet(path), Reader(where)
    lines = text.split("\n")
    reader.start(lines[0])
    head = reader.need(r".*?: ([\d,]+) rows? x (\d+) columns?(?: \(([\d,]+) duplicate rows?\))?\.")
    reader.end()
    reader.count("rows", head[1], sheet.rows)
    reader.count("columns", head[2], len(sheet.names))
    if int(head[2]) != len(sheet.names):  # read as another table: nothing else can be compared
        return reader.found
    reader.count("duplicate rows", head[3] or "0", int(sheet.raw.duplicated().sum()))
    place = 1
    if lines[place].startswith("Above the header: "):
        with open(path, encoding="utf-8") as file:
            above = re.findall(r"\w+", " ".join(itertools.takewhile(lambda line: line.startswith("#"), file)))
        told = re.findall(r"\w+", lines[place].partition(": ")[2])
        reader.note("comment above the header", lines[place], " ".join(above)[:200], told == above[:len(told)] and bool(told))
        place += 1
    while not lines[place].startswith("Columns:"):  # every one of these files has a point before its decimals
        reader.note("decimal mark", lines[place], "a point", False)
        place += 1
    place += 1
    for i in range(len(sheet.names)):
        reader.start(lines[place])
        _column(sheet, i, reader)
        reader.end()
        place += 1
    if place < len(lines) and lines[place] == "Relationships:":
        place += 1
        while place < len(lines) and lines[place].startswith("- "):
            reader.start(lines[place])
            _relationship(sheet, reader)
            reader.end()
            place += 1
    for line in lines[place:]:
        _example(sheet, line, reader)
    return reader.found


def _column(sheet: Sheet, i: int, r: Reader) -> None:
    r.need("- ")
    sheet.called[i] = called(r, sheet.names[i])
    r.need(" ")
    if r.take(r"\(empty\)"):
        r.note("type", "empty", f"{len(sheet.texts(i))} values", len(sheet.texts(i)) == 0)
        return
    kind = r.need(r"\((integer|numeric|category|date/time|yes/no|identifier|text)")[1]
    texts = sheet.texts(i)
    if kind in ("integer", "numeric") and (unit := r.take(r", ([^\d,()][^,()]*?)(?=, [\d.]+%? missing|\))")):
        sheet.units[i] = unit[1]
        r.note("unit", unit[1], f"in {texts.str.contains(unit[1].removesuffix('s'), regex=False).mean():.1%} of the values",
               texts.str.contains(unit[1].removesuffix("s"), regex=False).mean() >= 0.95)
    if counted := r.take(r", (\d+) (?:values?|unique|distinct)"):
        r.count("distinct values", counted[1], texts.nunique())
    absent = int(sheet.missing(i).sum())
    if exact := r.take(r", (\d+) missing \((\d+\.\d\d)%\)"):
        r.count("missing values", exact[1], absent)
        r.note("missing share", exact[2] + "%", f"{absent / sheet.rows:.3%}",
               abs(float(exact[2]) - 100 * absent / sheet.rows) <= 0.005 + 1e-9)
    elif rough := r.take(r", (\d+\.\d)% missing"):
        r.note("missing share", rough[1] + "%", f"{absent / sheet.rows:.3%}",
               abs(float(rough[1]) - 100 * absent / sheet.rows) <= 0.05 + 1e-9)
    else:
        r.note("missing values", "none", absent, absent == 0)
    if kind == "text":
        length = r.need(rf", median length ({NUMBER})\): e\.g\. ")[1]
        r.number("median length", length, float(np.median(texts.str.len())))
        r.need(r".*")
    elif kind == "identifier":
        r.need(r"\)")
        if ends := r.take(r": (-?\d+ to -?\d+)"):
            numbers = sheet.aligned(i)
            expected = f"{np.nanmin(numbers):.0f} to {np.nanmax(numbers):.0f}"
            r.note("ends of an identifier", ends[1], expected, ends[1] == expected)
    elif kind == "yes/no":
        yes = r.need(rf"\): ({SHARE}) yes")[1]
        r.share("share of yes", yes, float(texts.str.strip().str.lower().isin(["true", "yes", "y", "t"]).mean()))
    elif kind == "category":
        _category(texts, r)
    elif kind == "date/time":
        _dates(texts, r)
    else:
        _numeric(sheet, i, kind, r)


def _category(texts: pd.Series[str], r: Reader) -> None:
    r.need(r"\): ")
    shares: dict[str, set[float]] = {}
    for value, share in texts.value_counts(normalize=True).items():
        shares.setdefault(short(value), set()).add(float(share))
    listed = 0
    while listed < 5:
        name = max((v for v in shares if r.line.startswith(v + " ", r.at)), key=len, default=None)
        if name is None:
            break
        r.at += len(name) + 1
        printed = r.need(SHARE)[0]
        r.share("share of a category", printed, min(shares[name], key=lambda s: abs(s - float(printed.strip("<>%")) / 100)))
        listed += 1
        if not r.take(r", (?!\+\d+ more$)"):
            break
    more = r.take(r", \+(\d+) more")
    r.count("further categories", more[1] if more else "0", max(0, texts.nunique() - listed))


def _numeric(sheet: Sheet, i: int, kind: str, r: Reader) -> None:
    numbers = sheet.aligned(i)
    present = numbers[~np.isnan(numbers)]
    x = present[np.isfinite(present)]
    if everything := r.take(r"\): all (\d+) values infinite"):
        r.count("infinite values", everything[1], len(present))
        return
    size = float(np.abs(x).max())
    r.need(r"\): ")
    r.note("type", kind, "integer" if (x == np.round(x)).all() else "numeric", (kind == "integer") == bool((x == np.round(x)).all()))
    q1, q3 = np.percentile(x, 25), np.percentile(x, 75)
    if few := r.take(r"only (\d+) values?: "):
        values, counts = np.unique(x, return_counts=True)
        r.count("distinct values", few[1], len(values))
        for value, count in zip(values, counts):
            shown = r.need(rf"({NUMBER}) \(({SHARE})\), ")
            r.number("value", shown[1], float(value))
            r.share("share of a value", shown[2], count / len(x))
    else:
        for name, expected in (("min", x.min()), ("p25", q1), ("median", np.median(x)), ("p75", q3), ("max", x.max())):
            r.number(name, r.need(rf"{name} ({NUMBER}), ")[1], float(expected), size)
    r.number("mean", r.need(rf"mean ({NUMBER}), ")[1], float(x.mean()), size)
    r.number("standard deviation", r.need(rf"std ({NUMBER})")[1], float(x.std(ddof=1)) if len(x) > 1 else 0.0, size)
    r.take("; ")
    fences = {"above": q3 + 3 * (q3 - q1), "below": q1 - 3 * (q3 - q1)}
    beyond = {"above": int((x > fences["above"]).sum()), "below": int((x < fences["below"]).sum())}
    for side in ("above", "below"):
        if far := r.take(rf"(\d+) far {side} ({NUMBER})"):
            r.count("outliers", far[1], beyond[side])
            r.number("outlier fence", far[2], float(fences[side]), size)
            farthest = np.sort(x)[::-1][:3] if side == "above" else np.sort(x)[:3]
            if listed := r.take(rf" \(({NUMBER}(?:, {NUMBER})*)(, \.\.\.)?\)"):
                shown = listed[1].split(", ")
                r.note("number of extreme values", listed[0], beyond[side], len(shown) == min(3, beyond[side]) and bool(listed[2]) == (beyond[side] > 3))
                for value, expected in zip(shown, farthest):
                    r.number("extreme value", value, float(expected), size)
            else:
                r.note("number of extreme values", "none", beyond[side], beyond[side] == 1)
            r.take(", ")
        elif q3 > q1:
            r.note("outliers", "none", beyond[side], beyond[side] == 0)
    negative = r.take(r"(\d+) negative(?:, )?")
    r.count("negative values", negative[1] if negative else "0", int((x < 0).sum()))
    if zeros := r.take(rf"({SHARE}) zeros(?:, )?"):
        r.share("share of zeros", zeros[1], float((x == 0).mean()))
    if skewed := r.take(r"(right|left)-skewed(?:, )?"):
        skewness = float(stats.skew(x))
        r.note("direction of skew", skewed[1], f"skewness {skewness:.2f}", skewness > 0 if skewed[1] == "right" else skewness < 0)
    infinite = r.take(r"(\d+) infinite(?:, )?")
    r.count("infinite values", infinite[1] if infinite else "0", len(present) - len(x))
    odd = r.take(r"(\d+) not (?:a number|numbers)")
    r.count("values that are not numbers", odd[1] if odd else "0", sheet.rows - int(sheet.missing(i).sum()) - len(present))


def _dates(texts: pd.Series[str], r: Reader) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        moments = pd.to_datetime(texts.str.strip(), errors="coerce", format="mixed").dropna().sort_values()
    span = r.need(rf"\): ({MOMENT}) to ({MOMENT})(?: UTC(?:[+-]\d\d:\d\d)?)?")
    r.note("first date", span[1], moments.iloc[0], pd.Timestamp(span[1]) == moments.iloc[0].tz_localize(None))
    r.note("last date", span[2], moments.iloc[-1], pd.Timestamp(span[2]) == moments.iloc[-1].tz_localize(None))
    if repeated := r.take(r", (\d+) distinct values, about (\d+) rows each"):
        r.count("distinct dates", repeated[1], texts.nunique())
        r.note("rows per date", repeated[2], f"{len(texts) / texts.nunique():.2f}",
               abs(int(repeated[2]) - len(texts) / texts.nunique()) <= 0.5)
    elif step := r.take(r", every (?:(\d+(?:\.\d+)?) )?(second|minute|hour|day|week|month|year)s?( \(irregular\))?(?:, (\d+) gaps?)?"):
        _step(moments.to_numpy("datetime64[us]"), step, r)
    odd = r.take(r"; (\d+) not (?:a date|dates)")
    r.count("values that are not dates", odd[1] if odd else "0", len(texts) - len(moments))


def _step(moments: np.ndarray[Any, Any], step: re.Match[str], r: Reader) -> None:
    """The usual distance between neighbouring times, and the places where it is larger."""
    apart = np.diff(moments).astype("timedelta64[us]").astype(float) / 1e6
    apart = apart[apart > 0]
    size, unit, irregular, gaps = step.groups()
    printed = float(size or 1) * SECONDS[unit]
    slack = 0.06 if unit in ("month", "year") else 0.01
    if irregular:  # of an even number of steps, any value from one of the two in the middle to the other is a median
        middle = np.sort(apart)[[(len(apart) - 1) // 2, len(apart) // 2]]
        r.note("time step", f"{size or 1} {unit}", f"a median of {middle[0]:.6g} to {middle[1]:.6g} seconds",
               middle[0] * (1 - slack) <= printed <= middle[1] * (1 + slack))
        return
    steps, counts = np.unique(apart, return_counts=True)
    usual = float(steps[counts.argmax()])
    r.note("time step", f"{size or 1} {unit}", f"{usual:.6g} seconds", abs(printed - usual) <= slack * usual)
    r.count("gaps", gaps or "0", int((apart > 1.5 * usual).sum()))


def _relationship(sheet: Sheet, r: Reader) -> None:
    names = {name: i for i, name in sheet.called.items()}
    r.need("- ")
    if r.take("(?:other )?correlations: "):
        _correlations(sheet, r)
        return
    for first in sorted((n for n in names if r.line.startswith(n, r.at)), key=len, reverse=True):
        start = r.at
        r.at += len(first)
        for second in sorted(names, key=len, reverse=True):
            if r.take(re.escape(f" and {second}: r = ")):
                _correlation(sheet, names[first], names[second], r)
                return
            if r.take(re.escape(f" by {second}: ")):
                _groups(sheet, names[first], names[second], second, r)
                return
        r.at = start
    raise ValueError(f"{r.where}: cannot read {r.line!r}")


def _correlations(sheet: Sheet, r: Reader) -> None:
    """One column after the other, each with its partners: "a with b 0.41, c -0.12; d with e 0.03"."""
    names = sorted(((name, i) for i, name in sheet.called.items()), key=lambda item: -len(item[0]))

    def column(behind: str) -> int:
        """The column with the longest name that stands here and has this behind it."""
        for name, i in names:
            if r.take(re.escape(name) + behind):
                return i
        raise ValueError(f"{r.where}: no column at {r.line[r.at:r.at + 80]!r}")

    while not r.take("all others weaker"):
        first = column(" with ")
        while True:
            _correlation(sheet, first, column(r" (?=-?\d\.\d\d(?:[,;]|$))"), r, r"(-?\d\.\d\d)")
            if not r.take(", "):
                break
        if not r.take("; "):
            return


def _correlation(sheet: Sheet, a: int, b: int, r: Reader,
                 pattern: str = r"(-?\d\.\d\d) \((?:strong|moderate) (?:positive|negative)\)") -> None:
    shown = r.need(pattern)
    x, y = sheet.aligned(a), sheet.aligned(b)
    both = np.isfinite(x) & np.isfinite(y)
    expected = float(stats.pearsonr(x[both], y[both]).statistic)
    r.note("correlation", shown[1], f"{expected:.4f}", abs(float(shown[1]) - expected) <= 0.005 + 1e-9)


def _groups(sheet: Sheet, value: int, by: int, name: str, r: Reader) -> None:
    numbers, labels = sheet.aligned(value), sheet.raw.iloc[:, by]
    keep = np.isfinite(numbers) & ~sheet.missing(by)
    grouped = pd.Series(numbers[keep]).groupby(labels[keep].to_numpy())
    size = float(np.abs(numbers[keep]).max())
    means: dict[str, list[float]] = {}
    for label, mean in grouped.mean().items():
        means.setdefault(short(label), []).append(float(mean))
    listed = r.line[r.at:r.line.rindex(f" ({name} explains ")]
    for _ in range(min(6, len(grouped))):
        group = max((m for m in means if r.line.startswith(m + " ", r.at)), key=len, default=None)
        if group is None:  # a group of the file is not in the text, so the share of the variance is another one too
            r.note("mean of a group", listed, f"{len(grouped)} groups: {', '.join(means)}", False)
            r.at = len(r.line)
            return
        r.at += len(group) + 1
        printed = r.need(NUMBER)[0]
        r.number("mean of a group", printed, min(means[group], key=lambda m: abs(m - read(printed))), size)
        r.take(", ")
    printed = r.need(re.escape(f" ({name} explains ") + rf"({SHARE}) of the variance\)")[1]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        f = float(stats.f_oneway(*(g.to_numpy() for _, g in grouped)).statistic)
    between, within = len(grouped) - 1, int(keep.sum()) - len(grouped)
    r.share("share of variance", printed, 1.0 if math.isinf(f) else f * between / (f * between + within))


def _example(sheet: Sheet, line: str, r: Reader) -> None:
    """An example row must be a row of the file, and the one that its label promises."""
    r.start(line)
    which = r.need(r"Example \((first row|last row|highest .*?|lowest .*?)\): (?=" + re.escape(sheet.called[0]) + "=)")[1]
    rows = np.arange(sheet.rows)
    if which == "first row":
        rows = rows[:1]
    elif which == "last row":
        rows = rows[-1:]
    else:
        side, name = which.split(" ", 1)
        x = sheet.aligned(next(i for i, n in sheet.called.items() if n == name))
        x = np.where(np.isfinite(x), x, np.nan)
        rows = np.flatnonzero(x == (np.nanmax(x) if side == "highest" else np.nanmin(x)))
    printed, agrees = r.line[r.at:], False
    for row in rows:
        expected = ", ".join(f"{sheet.called[i]}={short(v)}" for i, v in enumerate(sheet.raw.iloc[row]))
        full = r.line[:r.at] + expected
        agrees = agrees or r.line == (full if len(full) <= 300 else full[:297] + "...")
    r.note("example row", printed[:60], "a row of the file", agrees)


# --- series ----------------------------------------------------------------------------------------------

def series_figures(values: Sequence[float], times: Sequence[datetime] | None, text: str, where: str) -> list[Figure]:
    """Every figure in the digest of a series without missing values."""
    y, r = np.asarray(values, float), Reader(where)
    n, size = len(y), float(np.abs(values).max())
    stamps = None
    if times is not None:
        order = np.argsort(np.asarray(times, "datetime64[us]"), kind="stable")
        y, stamps = y[order], pd.DatetimeIndex(np.asarray(times, "datetime64[us]")[order])
    x = np.arange(n, dtype=float) if stamps is None else (stamps - stamps[0]).total_seconds().to_numpy() / 86400

    def places(at: str) -> list[int]:
        return [int(at[1:])] if stamps is None else [int(i) for i in np.flatnonzero(stamps == pd.Timestamp(at))]

    place = np.arange(n)  # on a grid of equal steps, when the times have one
    lengths, counts = np.unique(np.diff(x)[np.diff(x) > 0], return_counts=True)
    usual_step = float(lengths[counts.argmax()])  # in days, or in points without times
    lines = {line.split(":", 1)[0].split(" of the ")[0].split(" (")[0]: line for line in text.split("\n")[1:]}
    r.start(text.split("\n")[0])
    head = r.need(rf"Series .*?: ([\d,]+) points?(?:, ({MOMENT}) to ({MOMENT}))?")
    r.count("points", head[1], n)
    if stamps is not None:
        r.note("first date", head[2], stamps[0], pd.Timestamp(head[2]) == stamps[0])
        r.note("last date", head[3], stamps[-1], pd.Timestamp(head[3]) == stamps[-1])
        step = r.take(r", every (?:(\d+(?:\.\d+)?) )?(second|minute|hour|day|week|month|year)s?( \(irregular\))?(?:, (\d+) gaps?(?= \())?")
        if step:
            _step(stamps.to_numpy("datetime64[us]"), step, r)
        grid = _grid(stamps, float(step[1] or 1), step[2]) if step and not step[3] else place
        if absent := r.take(r" \((\d+) points? missing\)"):
            r.count("points missing", absent[1], grid[-1] + 1 - len(np.unique(grid)))
        repeated = r.take(r", (\d+) repeated times?")
        if not repeated:
            place = grid
        r.count("repeated times", repeated[1] if repeated else "0", int((np.diff(x) == 0).sum()))
    r.need(r"\.")
    r.end()

    r.start(lines.pop("Level"))
    level = r.need(rf"Level: mean ({NUMBER}), median ({NUMBER}), std ({NUMBER}); min ({NUMBER}) at ({AT}); max ({NUMBER}) at ({AT}); first ({NUMBER}), last ({NUMBER})\.")
    r.end()
    for kind, printed, expected in (("mean", level[1], y.mean()), ("median", level[2], np.median(y)), ("standard deviation", level[3], y.std(ddof=1)),
                                    ("min", level[4], y.min()), ("max", level[6], y.max()), ("first value", level[8], y[0]), ("last value", level[9], y[-1])):
        r.number(kind, printed, float(expected), size)
    r.note("place of the minimum", level[5], int(y.argmin()), any(y[i] == y.min() for i in places(level[5])))
    r.note("place of the maximum", level[7], int(y.argmax()), any(y[i] == y.max() for i in places(level[7])))

    # slopes are told in the longest unit of which the series has at least three
    pace = "point" if stamps is None else next((u for u in ("year", "day", "hour", "minute") if 86400 * x[-1] >= 3 * SECONDS[u]), "second")
    unit = 1.0 if stamps is None else SECONDS[pace] / 86400

    def robust_slope(kind: str, printed: str, some: np.ndarray[Any, Any], a: int, b: int) -> float:
        """The median slope of the points from a to b, and a note of how it is printed."""
        slope = float(stats.theilslopes(some[a:b], x[a:b])[0]) if b - a <= 3000 else _median_slope(read(printed) / unit, x[a:b], some[a:b])
        r.number(kind, printed, slope * unit, size * unit / max(x[b - 1] - x[a], 1e-9))
        return slope

    tenth = max(1, n // 10)
    if line := lines.pop("Trend", None):
        r.start(line)
        trend = r.need(rf"Trend: (rising|falling|flat) \(robust slope ({NUMBER}) per {pace}(?:, last tenth vs first tenth ([+-]\d+\.\d)%)?\)\.")
        r.end()
        slope = robust_slope("robust slope", trend[2], y, 0, n)
        if trend[3]:
            _change(r, "last tenth vs first tenth", trend[3], y[-tenth:].mean(), y[:tenth].mean())
    period, plain = None, y
    if line := lines.pop("Seasonality", None):
        r.start(line)
        season = r.need(rf"Seasonality: repeats every (\d+) points(?: \((?:one (\w+)|({NUMBER}) hours)\))?, autocorrelation (-?\d\.\d\d)\.")
        r.end()
        period = int(season[1])
        if season[2]:  # a month or a year has no fixed length
            r.note("name of the period", season[2], f"{period * usual_step:.6g} days", abs(period * usual_step * 86400 / SECONDS[season[2]] - 1) < 0.09)
        elif season[3]:
            r.number("hours of the period", season[3], period * usual_step * 24)
        plain = _without_season(y, place, period)
        level = signal.detrend(y)
        expected = float(acf(_pulled_in(level, 4 * _usual(level - np.median(level))), nlags=period, fft=True)[period])
        r.note("autocorrelation", season[4], f"{expected:.4f}", abs(float(season[4]) - expected) <= 0.005 + 1e-9)
    changes: list[tuple[int, str, str, str]] = []
    for kind, title in (("level", "Level shifts"), ("trend", f"Trend changes (per {pace})")):
        if line := lines.pop(title.split(" (")[0], None):
            r.start(line)
            r.need(re.escape(title) + ": ")
            while change := r.need(rf"at ({AT}) ({NUMBER}) -> ({NUMBER})"):
                changes.append((places(change[1])[0], kind, change[2], change[3]))
                if not r.take("; "):
                    break
            r.need(r"\.")
            r.end()
    changes.sort()
    span = max(10, period or 0, n // 20)
    for before, (i, kind, *printed), after in zip([0, *(c[0] for c in changes)], changes, [*(c[0] for c in changes[1:]), n]):
        if kind == "trend":  # the median slope of all points up to the next change
            robust_slope("slope before a change of trend", printed[0], plain, before, i)
            robust_slope("slope after a change of trend", printed[1], plain, i, after)
            continue
        for side, text_of, some in (("before", printed[0], plain[max(before, i - span):i]), ("after", printed[1], plain[i:min(after, i + span)])):
            reach = 4 * 1.4826 * float(stats.median_abs_deviation(some))
            r.number(f"level {side} a shift", text_of, float(_pulled_in(some, reach).mean()), size)

    half = min(max((period or 12) + 1, 5), 51) // 2
    smooth = pd.Series(y).rolling(2 * half + 1, center=True, min_periods=1).median().to_numpy()
    if line := lines.pop("Anomalies", None):
        z = _scores((plain if period and place[-1] >= 3 * period - 1 else y) - slope * x)
        far = np.flatnonzero(np.abs(z) >= 5)
        events = [e for e in np.split(far, np.flatnonzero(np.diff(far) > half) + 1) if len(e)]
        strongest = {int(e[np.abs(z[e]).argmax()]) for e in events}
        r.start(line)
        if r.take(r"Anomalies: none \(robust z-score 5 or more\)\."):
            total = 0
        else:
            r.need("Anomalies: ")
            total = 0
            while point := r.take(rf"({AT}) ({NUMBER}) \(z ([+-]\d+\.\d)\)(?:; )?"):
                total += 1
                i = max(places(point[1]), key=lambda i: abs(z[i]))
                r.note("strongest point of its event", point[1], sorted(strongest)[:20], i in strongest)
                r.number("value of an anomaly", point[2], float(y[i]), size)
                r.note("z of an anomaly", point[3], f"{z[i]:.3f}", abs(float(point[3]) - z[i]) <= 0.05 + 1e-5 * abs(z[i]))
            more = r.take(r"(\d+) more")
            total += int(more[1]) if more else 0
            r.need(r"\.")
        r.end()
        r.count("number of anomalies", str(total), len(events))
    if line := lines.pop("Recent", None):
        r.start(line)
        recent = r.need(rf"Recent: last (\d+) points mean ({NUMBER}) vs ({NUMBER}) before(?: \(([+-]\d+\.\d)%\))?\.")
        r.end()
        k = int(recent[1])
        now, before = float(y[-k:].mean()), float(y[-2 * k:-k].mean())
        r.number("recent mean", recent[2], now, size)
        r.number("mean before", recent[3], before, size)
        if recent[4]:
            _change(r, "recent change", recent[4], now, before)
    if line := lines.pop("Shape", None):
        r.start(line)
        shape = r.need(r"Shape( of the rolling median)? \((\d+) key points\): ")
        curve = smooth if shape[1] else y
        r.count("number of key points", shape[2], line.count(", ") + 1)
        while point := r.take(rf"({AT}) ({NUMBER})(?:, |\.$)"):
            i = min(places(point[1]), key=lambda i: abs(curve[i] - read(point[2])))
            r.number("point of the shape", point[2], float(curve[i]), size)
        r.end()
    if lines:
        raise ValueError(f"{where}: unread lines {sorted(lines)}")
    return r.found


def _grid(stamps: pd.DatetimeIndex, size: float, unit: str) -> np.ndarray[Any, Any]:
    """The place of every time on a grid of equal steps, so that gaps keep their length. Months and years are
    counted in the calendar."""
    if unit in ("month", "year"):
        months = (stamps.year * 12 + stamps.month).to_numpy()
        return np.rint((months - months[0]) / (size * (12 if unit == "year" else 1))).astype(int)
    seconds = (stamps - stamps[0]).total_seconds().to_numpy()
    steps, counts = np.unique(np.diff(seconds), return_counts=True)
    return np.rint(seconds / steps[counts.argmax()]).astype(int)


def _usual(distances: np.ndarray[Any, Any]) -> float:
    """A robust standard deviation: from the median distance or, if that gives more, from what nine of ten stay
    within. When these are zero, from what 95% stay within, and when that is zero, from the mean distance."""
    far = np.abs(distances)
    nine, most = np.quantile(far, (0.9, 0.95), method="lower")
    return float(max(1.4826 * np.median(far), nine / 1.645) or most / 1.96 or 1.2533 * far.mean())


def _pulled_in(values: np.ndarray[Any, Any], reach: float) -> np.ndarray[Any, Any]:
    return np.clip(values, np.median(values) - reach, np.median(values) + reach)


def _without_season(y: np.ndarray[Any, Any], place: np.ndarray[Any, Any], period: int) -> np.ndarray[Any, Any]:
    """What is usual at a place in the cycle: the median over all cycles of the distance from the mean of the whole
    cycle around the point. At the ends that is the first or the last whole cycle."""
    until = pd.Series(y, index=place).reindex(range(place[-1] + 1)).rolling(period, min_periods=1).mean().to_numpy()
    cycle = until[np.clip(place - period // 2, 0, place[-1] + 1 - period) + period - 1]
    usual = pd.Series(y - cycle).groupby(place % period).median()
    return y - usual.loc[place % period].to_numpy() + usual.mean()


def _scores(y: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """Robust z-scores of the distance from the median of the tenth of the series around each point (at least 13
    and at most 10,001 points). The first and last points have the window on one side only and are measured by how
    far all points are from the window on that side."""
    half = max(6, min(len(y) // 20, 5000))
    middle = pd.Series(y).rolling(2 * half + 1, center=True).median().to_numpy()
    move = 1.4826 / math.sqrt(2) * float(np.median(np.abs(np.diff(y))))
    rounding = 1e-9 * float(np.abs(y).max())
    at, z = np.arange(len(y)), np.zeros(len(y))
    for shift, judged in ((0, (at >= half) & (at < len(y) - half)), (half, at < half), (-half, at >= len(y) - half)):
        apart = y - pd.Series(middle).shift(-shift).to_numpy()
        apart -= np.nanmedian(apart)
        apart[np.abs(apart) <= rounding] = 0
        spread = max(_usual(apart[~np.isnan(apart)]), move)
        if spread > rounding:
            z[judged] = apart[judged] / spread
    return z


def _median_slope(printed: float, x: np.ndarray[Any, Any], y: np.ndarray[Any, Any]) -> float:
    """The median of the slopes between all pairs of points. A long series has too many to keep them all: those
    near the printed value are kept and the smaller ones counted, which tells where the median lies."""
    near = 1e-3 * abs(printed) or 1e-15 * float(np.abs(y).max())
    pairs = smaller = 0
    kept = []
    for lag in range(1, len(x)):
        apart = x[lag:] - x[:-lag]
        slopes = (y[lag:] - y[:-lag])[apart > 0] / apart[apart > 0]
        pairs += len(slopes)
        smaller += int((slopes < printed - near).sum())
        kept.append(slopes[np.abs(slopes - printed) <= near])
    close = np.sort(np.concatenate(kept))
    low, high = (pairs - 1) // 2 - smaller, pairs // 2 - smaller
    return float(close[low] + close[high]) / 2 if low >= 0 and high < len(close) else math.nan  # nan: it lies elsewhere


def _change(r: Reader, kind: str, printed: str, after: float, before: float) -> None:
    expected = 100 * (after - before) / abs(before)
    r.note(kind, printed + "%", f"{expected:.3f}%", abs(float(printed) - expected) <= 0.05 + 1e-9 * abs(expected))
