"""Command line interface: ``brillq-digest table`` and ``brillq-digest series``."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from . import __version__
from ._console import echo, run_cli
from .load import load_table
from .series import digest_table_series, profile_series, render_series
from .table import profile_table, render_table


def _json_default(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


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
    try:
        text = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8-sig")
    except OSError as error:
        echo(f"brillq-digest: {error}", file=sys.stderr)
        return 2
    name = "stdin" if args.file == "-" else Path(args.file).name
    if args.command == "table":
        profile = profile_table(text)
        if args.json:
            echo(json.dumps(profile, indent=2, default=_json_default))
        else:
            echo(render_table(profile, args.budget, name))
        return 0
    columns = load_table(text)
    try:
        if args.json:
            values = args.values or [c for c in columns if c != args.time_column]
            times = columns[args.time_column] if args.time_column else None
            out = [profile_series(columns[v], times, name=v) for v in values]
            echo(json.dumps(out, indent=2, default=_json_default))
        elif args.time_column:
            echo(digest_table_series(columns, args.time_column, args.values, args.budget))
        else:
            values = args.values or list(columns)
            share = max(150, args.budget // max(1, len(values)))
            echo("\n\n".join(render_series(profile_series(columns[v], name=v), share) for v in values))
    except KeyError as error:
        echo(f"brillq-digest: {error}", file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    """Entry point: welcome screen without arguments, the demo, and messages instead of tracebacks."""
    from . import demo

    return run_cli(_main, "brillq-digest", argv, intro=demo.intro, demo=demo.run)


if __name__ == "__main__":
    raise SystemExit(main())
