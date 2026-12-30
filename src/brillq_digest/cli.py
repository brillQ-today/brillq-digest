"""Command line interface: ``brillq-digest table`` and ``brillq-digest series``."""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from . import __version__
from ._console import echo, run_cli
from .load import decode, parse_csv
from .series import numeric_columns, profile_series, render_series
from .table import profile_table, render_table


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
    sub.add_parser("demo", help="a short tour on built-in sample data, no setup needed")
    table = sub.add_parser("table", help="describe a CSV table")
    table.add_argument("file", help="CSV file, or - for stdin")
    table.add_argument("--budget", type=int, default=800, help="approximate tokens (default 800)")
    table.add_argument("--json", action="store_true", help="print the full profile as JSON")
    series = sub.add_parser("series", help="describe columns of a CSV file as time series")
    series.add_argument("file", help="CSV file, or - for stdin")
    series.add_argument("--time", dest="time_column", help="time column (default: none, use row order)")
    series.add_argument("--value", action="append", dest="values", help="value column (repeat; default: all numeric)")
    series.add_argument("--budget", type=int, default=800)
    series.add_argument("--json", action="store_true")
    return parser


def _main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    columns = parse_csv(_read(args.file))
    name = "stdin" if args.file == "-" else Path(args.file).name
    if args.command == "table":
        profile = profile_table(columns)
        echo(json.dumps(_plain(profile), indent=2) if args.json else render_table(profile, args.budget, name))
        return 0
    for wanted in (*([args.time_column] if args.time_column else []), *(args.values or [])):
        if wanted not in columns:
            raise ValueError(f"no column {wanted!r}; the columns are {', '.join(columns)}")
    values = args.values or numeric_columns(columns, args.time_column)
    times = columns[args.time_column] if args.time_column else None
    profiles = [profile_series(columns[v], times, name=v) for v in values]
    if args.json:
        echo(json.dumps(_plain(profiles), indent=2))
    elif not profiles:
        echo("No numeric columns to describe.")
    else:
        share = max(150, args.budget // len(profiles))
        echo("\n\n".join(render_series(p, share) for p in profiles))
    return 0


def main(argv: list[str] | None = None) -> int:
    """Entry point: welcome screen without arguments, the demo, and messages instead of tracebacks."""
    from . import demo

    return run_cli(_main, "brillq-digest", argv, intro=demo.intro, demo=demo.run)


if __name__ == "__main__":
    raise SystemExit(main())
