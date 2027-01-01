"""Loading tables from CSV, JSON, lists of rows, column dicts or data frames, and reading values."""

from __future__ import annotations

import codecs
import csv
import io
import itertools
import json
import math
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

MISSING = {"", "na", "n/a", "nan", "null", "none", "-", "--", "?", "#n/a", "nat"}  # in any spelling
AS_WRITTEN = {"", "NA", "N/A", "n/a", "#N/A", "NaN", "nan", "NULL", "null", "None", "NaT", "-", "--", "?"}
TRUE = {"true", "yes", "y", "t", "tak"}
FALSE = {"false", "no", "n", "f", "nie"}
_EN_GROUPED = re.compile(r"^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$")
_PL_NUMBER = re.compile(r"^[+-]?\d{1,3}([ \u00a0\u202f]\d{3})*(,\d+)?$|^[+-]?\d+,\d+$")
_CLOCK = r"(\d{1,2}):(\d\d)(?::(\d\d)(?:[.,](\d+))?)?\s*([ap]\.?m\.?)?\s*(z|utc|[+-]\d\d(?::?\d\d)?)?"
_DATE = re.compile(rf"(\d{{1,4}})([-./])(\d{{1,2}})\2(\d{{1,4}})(?:(?:t|,?\s+){_CLOCK})?", re.I)
_COMPACT = re.compile(r"(\d{4})(\d\d)(\d\d)(?:t(\d\d):?(\d\d)(?::?(\d\d)(?:[.,](\d+))?)?(z|[+-]\d\d(?::?\d\d)?)?)?", re.I)
_MONTH = re.compile(r"((?:1[5-9]|2[0-2])\d\d)[-/](0[1-9]|1[0-2])")
_VISIBLE = re.compile(r"\S")
_WEEK = re.compile(r"(\d{4})-?W(\d\d)(?:-?(\d))?", re.I)
_JSON = re.compile(r"\s*(?:\[\s*[\[{]|\{\s*[\"}])")  # no header of a CSV file begins like this
_DAY_MONTH = re.compile(r"(\d{1,2})([-/])(\d{1,2})\2\d{4}\b")

Columns = dict[str, list[Any]]
Field = tuple[Any, ...]  # the keys that lead to a value: ("customer", "city")


class Table(Columns):
    """Columns by name, and what the data says outside of its rows: ``beside`` holds the fields that an answer in
    JSON has next to its one list of rows, ``comment`` the lines that stand above the header of a CSV file."""

    def __init__(self, columns: Columns, beside: Mapping[str, Any] | None = None, comment: str = "") -> None:
        super().__init__(columns)
        self.beside, self.comment = dict(beside or {}), comment


def load_table(data: Any, *, delimiter: str | None = None) -> Columns:
    """Columns from a CSV or JSON path or text, rows (list of dicts or lists), a column dict, or a data frame.
    Every value is kept: columns whose names would be the same get distinct ones."""
    if isinstance(data, Table):
        return data
    if hasattr(data, "to_pydict") and hasattr(data, "column_names"):  # Arrow
        return _distinct((name, data.column(at).to_pylist()) for at, name in enumerate(data.column_names))
    if hasattr(data, "get_columns"):  # Polars
        return _distinct((column.name, column.to_list()) for column in data.get_columns())
    if hasattr(data, "to_dict") and hasattr(data, "columns"):
        if hasattr(data, "iloc"):  # pandas: to_dict would keep one of two columns with the same name
            return _distinct((name, data.iloc[:, at].tolist()) for at, name in enumerate(data.columns))
        return _distinct((name, list(values)) for name, values in data.to_dict("list").items())
    if isinstance(data, Mapping):
        if not any(_is_column(value) for value in data.values()):
            return _from_objects([data])
        return _distinct((name, list(value) if _is_column(value) else [_cell(value)]) for name, value in data.items())
    if isinstance(data, Path) or (isinstance(data, str) and _is_path(data)):
        return parse_text(decode(Path(data).read_bytes()), delimiter)
    if isinstance(data, str):
        return parse_text(data, delimiter)
    rows = list(data)
    if not rows:
        return {}
    if isinstance(rows[0], Mapping):
        return _from_objects(rows)
    if isinstance(rows[0], (list, tuple)):
        return _columns(rows[0], rows[1:])
    return {"value": rows}


def _is_column(value: Any) -> bool:
    return isinstance(value, Iterable) and not isinstance(value, (str, bytes, Mapping))


def _distinct(columns: Iterable[tuple[Any, list[Any]]]) -> Columns:
    """Columns under distinct names: of several with the same name, the second gets _2."""
    given = [(".".join(map(str, name)) if isinstance(name, tuple) else str(name), values) for name, values in columns]
    free = _free_names({name for name, _ in given})
    found: Columns = {}
    for name, values in given:
        found[free(name) if name in found else name] = values
    return found


def _free_names(taken: set[str]) -> Callable[[str], str]:
    """Gives a name that no column has yet, by a number at the end."""
    def free(name: str) -> str:
        number = 2
        while f"{name}_{number}" in taken:
            number += 1
        taken.add(f"{name}_{number}")
        return f"{name}_{number}"

    return free


def _from_objects(rows: Sequence[Mapping[Any, Any]]) -> Columns:
    """Columns of a list of objects. Fields of objects inside them get names such as ``customer.city``."""
    flat = [_fields(row) for row in rows]
    fields = dict.fromkeys(field for row in flat for field in row)
    inner = {field[:depth] for field in fields for depth in range(1, len(field))}
    for field in inner & fields.keys():  # {} in some rows and an object with fields in others holds no value
        if all(row.get(field) in (None, "{}") for row in flat):
            del fields[field]
    return {name: [row.get(field) for row in flat] for field, name in _field_names(fields).items()}


def _fields(row: Mapping[Any, Any], above: Field = ()) -> dict[Field, Any]:
    fields: dict[Field, Any] = {}
    for key, value in row.items():
        if isinstance(value, Mapping) and value:
            fields |= _fields(value, (*above, key))
        else:
            fields[(*above, key)] = _cell(value)
    return fields


def _field_names(fields: Iterable[Field]) -> dict[Field, str]:
    """A distinct name for every field, in the order of the data. The city inside a customer is ``customer.city``.
    When there is also a field that is itself called ``customer.city``, that one is written with quotation marks,
    ``"customer.city"``, whichever comes first."""
    sharing: dict[str, list[Field]] = {}
    for field in fields:
        sharing.setdefault(".".join(map(str, field)), []).append(field)
    free = _free_names(set(sharing))
    names: dict[Field, str] = {}
    for plain, same in sharing.items():
        same.sort(key=lambda field: (-len(field), [(type(key).__name__, str(key)) for key in field]))
        for at, field in enumerate(same):
            marked = ".".join(json.dumps(str(key), ensure_ascii=False) if "." in str(key) else str(key) for key in field)
            name = marked if len(same) > 1 else plain
            names[field] = free(name) if name in names.values() or (at and name in sharing) else name
    return names


def _is_path(text: str) -> bool:
    """Whether a string names a file. One line without a delimiter can be nothing else."""
    if "\n" in text or "\r" in text or not text.strip():
        return False
    try:
        if Path(text).is_file():
            return True
    except (OSError, ValueError):  # too long, or characters no file name can have
        return False
    if text.lstrip().startswith(("[", "{")):
        return False
    return not re.search(r"[,;\t|]", text) or text.lower().endswith((".csv", ".tsv", ".txt", ".json", ".jsonl"))


def decode(data: bytes) -> str:
    """UTF-8 text, or UTF-16 when the byte order mark says so (the "Unicode text" of spreadsheets)."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16")
    return data.decode("utf-8-sig")


def parse_text(text: str, delimiter: str | None = None) -> Columns:
    """Columns of a text in CSV, JSON or JSON Lines. A delimiter says that it is CSV."""
    text = text.lstrip("\ufeff")
    if delimiter is None and text.lstrip().startswith(("[", "{")):
        try:
            return _json_columns(_json_values(text))
        except json.JSONDecodeError as error:
            if _JSON.match(text):
                raise ValueError(f"the text begins like JSON but is not valid JSON: {error}") from None
        except RecursionError:
            raise ValueError("the JSON text is nested too deeply") from None
    return parse_csv(text, delimiter)


def _json_values(text: str) -> list[Any]:
    """The JSON values of a text one after the other: a single document, or JSON Lines."""
    decoder, values, begin = json.JSONDecoder(object_pairs_hook=_object), [], _VISIBLE.search(text)
    while begin:
        value, end = decoder.raw_decode(text, begin.start())
        values.append(value)
        begin = _VISIBLE.search(text, end)
    return values


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """An object of a JSON text. A name that it gives to several fields gets a number from the second on."""
    fields = dict(pairs)
    return fields if len(fields) == len(pairs) else _distinct(pairs)


def _json_columns(values: list[Any]) -> Columns:
    """Columns of a list of objects, lists or values, of an object of columns, or of the one list of objects in an object."""
    rows: Any = values if len(values) > 1 else values[0]
    if isinstance(rows, dict):
        lists = {name: value for name, value in rows.items() if isinstance(value, list)}
        filled = {name: value for name, value in lists.items() if value}
        tables = [name for name, value in filled.items() if all(isinstance(row, dict) for row in value)]
        if len(tables) > 1:
            raise ValueError(f"the JSON object holds several tables ({', '.join(tables)}); give one of them")
        if lists and not tables and len(lists) == len(rows) and len({len(value) for value in filled.values()}) < 2:
            return {name: [_cell(value) for value in column] for name, column in lists.items()}  # some can be empty
        if tables:
            around = _from_objects([{name: value for name, value in rows.items() if name != tables[0]}])
            said = {name: value for name, (value,) in around.items() if not is_missing(value) and value not in ("[]", "{}")}
            return Table(_from_objects(lists[tables[0]]), said)
        rows = [rows]
    if len(values) > 1 and all(isinstance(page, list) and all(isinstance(row, dict) for row in page) for page in rows):
        rows = [row for page in rows for row in page]  # answers of an API, page after page
    if all(isinstance(row, dict) for row in rows):
        return _from_objects(rows)
    if all(isinstance(row, list) for row in rows):
        named = all(isinstance(name, str) for name in rows[0])
        cells = [[_cell(value) for value in row] for row in rows]
        return _columns(cells[0], cells[1:]) if named else _columns([], cells)
    if any(isinstance(row, (dict, list)) for row in rows):
        raise ValueError("the JSON text is no table: its rows are neither all objects nor all lists")
    return {"value": rows}


def _cell(value: Any) -> Any:
    return json.dumps(value, ensure_ascii=False, default=str) if isinstance(value, (dict, list)) else value


def _above_header(text: str, delimiter: str | None) -> int:
    """Where the header begins below its comments, which are lines that start with #. The last of them is the
    header itself when it has as many fields as the line below."""
    start = above = 0
    while text.startswith(("#", "\n"), start):
        above, start = start if text[start] == "#" else above, text.find("\n", start) + 1 or len(text)
    comment, below = text[above:start].partition("\n")[0], text[start:].partition("\n")[0]
    marks = [mark for mark in delimiter or ",;\t|" if mark in below]
    if not comment or not marks:
        return 0
    if any(comment.count(mark) == below.count(mark) for mark in marks) and (
            comment[1:2] != " " or any(_number(field, "plain") is not None for field in re.split(r"[,;\t|]", below))):
        return above
    return start


def _delimiter(text: str) -> str:
    """The delimiter that splits the header and splits the rows after it into as many fields. A header
    that none of them splits means one column, whose values may hold a comma."""
    sample = text[:20000]
    best = (0.0, 0, "\x1f")
    for candidate in ",;\t|":
        rows = [row for row in csv.reader(io.StringIO(sample), delimiter=candidate, skipinitialspace=True) if row]
        if len(sample) < len(text) and len(rows) > 1:
            rows.pop()  # cut in the middle
        fields = len(rows[0]) if rows else 0
        if fields > 1:
            share = sum(1 for row in rows if len(row) == fields) / len(rows)
            if (share, fields) > best[:2]:
                best = (share, fields, candidate)
    return best[2]


def parse_csv(text: str, delimiter: str | None = None) -> Columns:
    """Columns of a CSV text; the delimiter is found when it is not given."""
    whole = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    begin = _above_header(whole, delimiter)
    text, comment = whole[begin:], "; ".join(filter(None, (line.strip("# \t").rstrip(".") for line in whole[:begin].split("\n"))))
    limit = csv.field_size_limit(min(sys.maxsize, 2**31 - 1))  # long texts are data, not an error
    try:
        delimiter = delimiter or _delimiter(text)
        rows = [row for row in csv.reader(io.StringIO(text), delimiter=delimiter, skipinitialspace=True) if row]
        if rows and len(rows[0]) > 1:  # a line of spaces is an empty line too
            rows = [row for row in rows if len(row) > 1 or row[0].strip()]
        if rows and "\n" in rows[-1][-1]:
            _check_quotes(text, delimiter, rows[-1][-1], whole.count("\n", 0, begin))
    finally:
        csv.field_size_limit(limit)
    return Table(_columns(rows[0], rows[1:]) if rows else {}, comment=comment)


def _check_quotes(text: str, delimiter: str, last: str, above: int) -> None:
    """A quotation mark that is never closed would swallow the rest of the file."""
    try:
        for _ in csv.reader(io.StringIO(text), delimiter=delimiter, skipinitialspace=True, strict=True):
            pass
    except csv.Error as error:
        if "unexpected end of data" in str(error):
            line = above + text.count("\n") - last.count("\n") + 1
            raise ValueError(f"the quotation mark opened in line {line} is never closed") from None


def _columns(header: Sequence[Any], body: Iterable[Sequence[Any]]) -> Columns:
    """Columns under distinct names; values beyond the header get columns of their own. An empty list is no row."""
    rows = [row for row in body if len(row)]
    width = len(header)
    for row in rows:
        if len(row) > width and any(not is_missing(v) for v in row[width:]):
            width = len(row)
    names = ["" if name is None else str(name).strip() for name in header] + [""] * (width - len(header))
    return _distinct((name or f"column_{i + 1}", [row[i] if i < len(row) else None for row in rows])
                     for i, name in enumerate(names))


def is_missing(value: Any, among_words: bool = False) -> bool:
    """Whether a value stands for a missing one. ``among_words``, only the spellings that programs write count,
    because "none" can be a treatment there and "Na" sodium; among numbers or dates neither can be a value."""
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() in AS_WRITTEN if among_words else value.strip().lower() in MISSING
    if type(value).__name__ in ("NaTType", "NAType"):  # pandas
        return True
    try:
        return bool(value != value)
    except Exception:
        return False


def numbers(values: Sequence[Any]) -> tuple[list[float | None], float]:
    """Values as finite floats (None when missing, infinite or not a number) and the share that parsed."""
    parsed, share = read_numbers(values)
    return [None if v is None or math.isinf(v) else v for v in parsed], share


def read_numbers(values: Sequence[Any]) -> tuple[list[float | None], float]:
    """Like ``numbers``, with infinite values kept."""
    missing = [is_missing(v) for v in values]
    present = len(values) - sum(missing)
    if not present:
        return [None] * len(values), 0.0
    best: tuple[float, list[float | None]] = (-1.0, [])
    for mode in ("plain", "en", "pl"):
        parsed = [None if gone else _number(v, mode) for v, gone in zip(values, missing)]
        share = sum(1 for v in parsed if v is not None) / present
        if share > best[0]:
            best = (share, parsed)
        if share == 1.0:
            break
    return best[1], best[0]


def _number(value: Any, mode: str) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            return float(value)
        except OverflowError:
            return math.inf if value > 0 else -math.inf
    text = str(value).strip().replace("%", "").strip()
    try:
        if mode == "plain":
            return float(text) if "_" not in text else None
        if mode == "en":
            if _EN_GROUPED.match(text):
                return float(text.replace(",", ""))
            return float(text) if "," not in text and "_" not in text else None
        if mode == "pl":
            if _PL_NUMBER.match(text):
                return float(re.sub(r"[ \u00a0\u202f]", "", text).replace(",", "."))
            return float(text) if text.lstrip("+-").isdigit() else None
    except ValueError:
        return None
    return None


def _moment(year: int, month: int, day: int, clock: Sequence[str | None]) -> datetime | None:
    hour, minute, second, fraction, half, zone = clock
    try:
        moment = datetime(year, month, day, int(hour or 0), int(minute or 0), int(second or 0),
                          int((fraction or "0")[:6].ljust(6, "0")))
        if half:
            if not 1 <= moment.hour <= 12:
                return None
            moment = moment.replace(hour=moment.hour % 12 + (12 if half.lower().startswith("p") else 0))
        if zone:
            digits = zone[1:].replace(":", "").ljust(4, "0") if zone[0] in "+-" else "0000"
            offset = timedelta(hours=int(digits[:2]), minutes=int(digits[2:]))
            moment = moment.replace(tzinfo=timezone(-offset if zone[0] == "-" else offset))
    except ValueError:
        return None
    return moment


def to_datetime(value: Any, day_first: bool = True) -> datetime | None:
    """A date or time in ISO or a common day and month order; ``day_first`` decides what 01/02/2024 is."""
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if is_missing(value) or isinstance(value, (int, float)):
        return None
    text = str(value).strip()
    if len(text) < 6 or not text[0].isdigit():
        return None
    if match := _DATE.fullmatch(text):
        first, separator, second, third, *clock = match.groups()
        if len(first) == 4 and len(third) <= 2:
            return _moment(int(first), int(second), int(third), clock)
        if len(first) > 2 or len(third) != 4:
            return None
        day, month = (first, second) if day_first or separator == "." else (second, first)
        return _moment(int(third), int(month), int(day), clock)
    if match := _MONTH.fullmatch(text):
        return datetime(int(match[1]), int(match[2]), 1)
    if match := _COMPACT.fullmatch(text):
        year, month, day, hour, minute, seconds, fraction, zone = match.groups()
        return _moment(int(year), int(month), int(day), (hour, minute, seconds, fraction, None, zone))
    if match := _WEEK.fullmatch(text):
        try:
            return datetime.fromisocalendar(int(match[1]), int(match[2]), int(match[3] or 1))
        except ValueError:
            return None
    return None


def _day_first(values: Iterable[Any]) -> bool:
    """The order of day and month in a column: what most of the values that leave no doubt say, else day first."""
    day = month = 0
    for value in values:
        match = _DAY_MONTH.match(value.strip()) if isinstance(value, str) else None
        if match:
            day += int(match[1]) > 12
            month += int(match[3]) > 12
    return day >= month


def datetimes(values: Sequence[Any]) -> tuple[list[datetime | None], float]:
    """Values as datetimes, read with one order of day and month, and the share that parsed. Times with
    different offsets are given in UTC (a time without an offset counts as UTC)."""
    present = [v for v in values if not is_missing(v)]
    if not present:
        return [None] * len(values), 0.0
    day_first = _day_first(present)
    known: dict[str, datetime | None] = {}
    parsed: list[datetime | None] = []
    for value in values:
        if isinstance(value, str):
            if value not in known:
                known[value] = to_datetime(value, day_first)
            parsed.append(known[value])
        else:
            parsed.append(None if is_missing(value) else to_datetime(value))
    share = sum(1 for m in parsed if m is not None) / len(present)
    if len({m.tzinfo for m in parsed if m is not None}) > 1:
        parsed = [None if m is None else (m.replace(tzinfo=timezone.utc) if m.tzinfo is None
                                          else m.astimezone(timezone.utc)) for m in parsed]
    return parsed, share


def timestamp(value: datetime) -> float:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.timestamp()


def label(moment: datetime) -> str:
    """The date, with as much of the time as is not zero."""
    text = moment.replace(tzinfo=None).isoformat(" ")
    if not (moment.hour or moment.minute or moment.second or moment.microsecond):
        return text[:10]
    return text.rstrip("0") if moment.microsecond else text if moment.second else text[:16]


def zone(moment: datetime) -> str:
    """" UTC+02:00", " Europe/Warsaw", or nothing for a time without a zone."""
    if moment.tzinfo is None:
        return ""
    return " " + str(getattr(moment.tzinfo, "key", None) or moment.tzinfo)


@dataclass
class Spacing:
    """How the times of sorted rows follow each other."""

    step: float  # seconds; the most common one, or the median when there is no regular step
    regular: bool
    positions: list[int]  # number of steps since the first time
    gaps: int
    gap_points: int
    repeated: int


def spacing(moments: Sequence[datetime]) -> Spacing | None:
    stamps = [timestamp(m) for m in moments]
    apart = [round(b - a, 6) for a, b in itertools.pairwise(stamps) if b > a]
    if not apart or not any(apart):
        return None
    step, count = Counter(d for d in apart if d).most_common(1)[0]
    middle = sorted(apart)[len(apart) // 2]
    if middle >= 28 * 86400 and (len({m.day for m in moments}) == 1
                                 or all((m + timedelta(days=1)).day == 1 for m in moments)):
        # months, quarters and years differ in length, so they are counted in the calendar
        months = [m.year * 12 + m.month for m in moments]
        unit, count = Counter(b - a for a, b in itertools.pairwise(months) if b > a).most_common(1)[0]
        positions = [round((m - months[0]) / unit) for m in months]
        regular = count >= 0.8 * len(apart)
    else:
        regular = count >= 0.8 * len(apart)
        step = step if regular else middle or step
        positions = [round((s - stamps[0]) / step) for s in stamps]
    holes = [b - a for a, b in itertools.pairwise(positions) if b - a > 1] if regular else []
    return Spacing(step, regular, positions, len(holes), sum(holes) - len(holes), len(stamps) - 1 - len(apart))


def booleans(values: Iterable[Any]) -> bool:
    """True when every present value is a yes/no value."""
    present = [v for v in values if not is_missing(v)]
    if not present:
        return False
    if all(isinstance(v, bool) for v in present):
        return True
    texts = {str(v).strip().lower() for v in present}
    return len(texts) <= 2 and all(t in TRUE or t in FALSE for t in texts)
