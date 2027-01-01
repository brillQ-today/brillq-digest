"""Command line interface: ``brillq-digest table`` and ``brillq-digest series``."""

from __future__ import annotations

import argparse
import json
import math
import sys
import warnings
from datetime import datetime
from pathlib import Path
from typing import Any

from . import __version__
from ._console import echo, report_option, run_cli, save_report
from .load import Columns, decode, parse_text
from .series import LEAST, numeric_columns, profile_series, render_series, render_several
from .table import profile_table, render_table
from .tokens import BudgetWarning, count_tokens, overrun


def _plain(value: Any) -> Any:
    """The value as JSON can hold it: no datetimes, and null for what is not a number."""
    if isinstance(value, dict):
        return {key: _plain(v) for key, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _read(file: str) -> str:
    if file != "-":
        return decode(Path(file).read_bytes())
    stream = getattr(sys.stdin, "buffer", None)
    return decode(stream.read()) if stream is not None else sys.stdin.read()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="brillq-digest",
        description="Describe a table or time series compactly and exactly, for a language model.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    report_option(sub.add_parser("demo", help="a short tour on built-in sample data, no setup needed"))
    table = sub.add_parser("table", help="describe a table in CSV or JSON")
    table.add_argument("file", help="CSV, JSON or JSON Lines file, or - for stdin")
    table.add_argument("--budget", type=int, default=800, help="tokens at most, names included (default 800)")
    table.add_argument("--json", action="store_true", help="print the full profile as JSON")
    report_option(table)
    series = sub.add_parser("series", help="describe columns of a table as time series")
    series.add_argument("file", help="CSV, JSON or JSON Lines file, or - for stdin")
    series.add_argument("--time", dest="time_column", help="time column (default: none, use row order)")
    series.add_argument("--value", action="append", dest="values", help="value column (repeat; default: all numeric)")
    series.add_argument("--budget", type=int, default=800, help="tokens at most for all of them together, names included (default 800)")
    series.add_argument("--json", action="store_true")
    report_option(series)
    return parser


def _series_report(args: argparse.Namespace, columns: Columns, times: list[Any] | None, profiles: list[dict[str, Any]]) -> None:
    from . import visual

    share = max(LEAST, args.budget // max(1, len(profiles)))
    items = [(profile, columns[profile["name"]], times, render_series(profile, share)) for profile in profiles if profile.get("points")]
    if not items:
        raise ValueError("no numeric column to draw")
    save_report(args.report, visual.draw_series(*items[0]), visual.report_series(items))


def _print(digest: str, budget: int) -> int:
    """The digest on the output. Exit code 1 and a message say that not even the shortest one fits the budget."""
    echo(digest)
    problem = overrun(digest, budget)
    if problem:
        echo(f"brillq-digest: {problem}", file=sys.stderr)
    return 1 if problem else 0


def _main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", BudgetWarning)  # said in one line instead
        return _digest(args)


def _digest(args: argparse.Namespace) -> int:
    text = _read(args.file)
    columns = parse_text(text)
    name = "stdin" if args.file == "-" else Path(args.file).name
    if args.command == "table":
        profile = profile_table(columns)
        digest = render_table(profile, args.budget, name)
        if args.report:
            from . import visual

            raw = count_tokens(text)
            save_report(args.report, visual.draw_table(profile, digest, raw, name), visual.report_table(profile, digest, raw, name))
        if not args.json:
            return _print(digest, args.budget)
        echo(json.dumps(_plain(profile), indent=2))
        return 0
    for wanted in (*([args.time_column] if args.time_column else []), *(args.values or [])):
        if wanted not in columns:
            raise ValueError(f"no column {wanted!r}; the columns are {', '.join(columns)}")
    values = args.values or numeric_columns(columns, args.time_column)
    times = columns[args.time_column] if args.time_column else None
    profiles = [profile_series(columns[v], times, name=v) for v in values]
    if args.report:
        _series_report(args, columns, times, profiles)
    if not args.json:
        return _print(render_several(profiles, args.budget, columns), args.budget)
    echo(json.dumps(_plain(profiles), indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    """Entry point: welcome screen without arguments, the demo, and messages instead of tracebacks."""
    from . import demo

    return run_cli(_main, "brillq-digest", argv, intro=demo.intro, demo=demo.run)
