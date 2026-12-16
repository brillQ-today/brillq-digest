"""Loading tables from CSV, lists of rows, column dicts or data frames, and reading values."""

from __future__ import annotations

import csv
import io
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MISSING = {"", "na", "n/a", "nan", "null", "none", "-", "--", "?", "#n/a", "nat"}
TRUE = {"true", "yes", "y", "t", "tak"}
FALSE = {"false", "no", "n", "f", "nie"}
_EN_GROUPED = re.compile(r"^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$")
_PL_NUMBER = re.compile(r"^[+-]?\d{1,3}([ \u00a0\u202f]\d{3})*(,\d+)?$|^[+-]?\d+,\d+$")
_DATE_FORMATS = [
    "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%d.%m.%Y", "%d/%m/%Y %H:%M", "%d/%m/%Y",
    "%m/%d/%Y %H:%M", "%m/%d/%Y", "%Y/%m/%d %H:%M", "%Y/%m/%d", "%Y-%m-%d %H:%M", "%Y%m%d",
]

Columns = dict[str, list[Any]]


def load_table(data: Any, *, delimiter: str | None = None) -> Columns:
    """Columns from a CSV path or text, rows (list of dicts or lists), a column dict, or a data frame."""
    if hasattr(data, "to_dict") and hasattr(data, "columns"):
        frame = data.to_dict("list")
        return {str(k): list(v) for k, v in frame.items()}
    if isinstance(data, Mapping):
        return {str(k): list(v) for k, v in data.items()}
    if isinstance(data, Path) or (isinstance(data, str) and "\n" not in data and Path(data).is_file()):
        text = Path(data).read_text(encoding="utf-8-sig")
        return _from_csv(text, delimiter)
    if isinstance(data, str):
        return _from_csv(data, delimiter)
    rows = list(data)
    if not rows:
        return {}
    if isinstance(rows[0], Mapping):
        names: list[str] = []
        for row in rows:
            for key in row:
                if key not in names:
                    names.append(key)
        return {str(name): [row.get(name) for row in rows] for name in names}
    if isinstance(rows[0], (list, tuple)):
        header, body = rows[0], rows[1:]
        return {str(name): [r[i] if i < len(r) else None for r in body] for i, name in enumerate(header)}
    return {"value": rows}


def _from_csv(text: str, delimiter: str | None) -> Columns:
    sample = text[:20000]
    if delimiter is None:
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            delimiter = ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = [row for row in reader if row]
    if not rows:
        return {}
    header = [name.strip() or f"column_{i + 1}" for i, name in enumerate(rows[0])]
    return {name: [r[i] if i < len(r) else None for r in rows[1:]] for i, name in enumerate(header)}


def is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return isinstance(value, str) and value.strip().lower() in MISSING


def numbers(values: Sequence[Any]) -> tuple[list[float | None], float]:
    """Values as floats (None when missing or not a number) and the share that parsed."""
    present = [v for v in values if not is_missing(v)]
    if not present:
        return [None] * len(values), 0.0
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in present):
        return [None if is_missing(v) else float(v) for v in values], 1.0
    best: tuple[float, list[float | None]] = (-1.0, [])
    for mode in ("plain", "en", "pl"):
        parsed = [_number(v, mode) for v in values]
        ok = sum(1 for v, p in zip(values, parsed) if not is_missing(v) and p is not None)
        share = ok / len(present)
        if share > best[0]:
            best = (share, parsed)
        if share == 1.0:
            break
    return best[1], best[0]


def _number(value: Any, mode: str) -> float | None:
    if is_missing(value) or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace("%", "").strip()
    try:
        if mode == "plain":
            return float(text)
        if mode == "en":
            if _EN_GROUPED.match(text):
                return float(text.replace(",", ""))
            return float(text) if "," not in text else None
        if mode == "pl":
            if _PL_NUMBER.match(text):
                return float(re.sub(r"[ \u00a0\u202f]", "", text).replace(",", "."))
            return float(text) if text.lstrip("+-").isdigit() else None
    except ValueError:
        return None
    return None


def to_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if is_missing(value) or isinstance(value, (int, float)):
        return None
    text = str(value).strip()
    if len(text) < 6 or not text[0].isdigit():
        return None
    candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        return datetime.fromisoformat(candidate)
    except ValueError:
        pass
    for pattern in _DATE_FORMATS:
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            continue
    return None


def datetimes(values: Sequence[Any]) -> tuple[list[datetime | None], float]:
    present = [v for v in values if not is_missing(v)]
    if not present:
        return [None] * len(values), 0.0
    parsed = [to_datetime(v) for v in values]
    ok = sum(1 for v, p in zip(values, parsed) if not is_missing(v) and p is not None)
    return parsed, ok / len(present)


def timestamp(value: datetime) -> float:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.timestamp()


def booleans(values: Iterable[Any]) -> bool:
    """True when every present value is a yes/no value."""
    present = [v for v in values if not is_missing(v)]
    if not present:
        return False
    if all(isinstance(v, bool) for v in present):
        return True
    texts = {str(v).strip().lower() for v in present}
    return len(texts) <= 2 and all(t in TRUE or t in FALSE for t in texts)
