"""Profiling a table: one summary per column, relationships between columns, example rows."""

from __future__ import annotations

import itertools
import math
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from .load import (
    TRUE,
    Columns,
    Table,
    booleans,
    datetimes,
    is_missing,
    label,
    load_table,
    numbers,
    read_numbers,
    spacing,
    timestamp,
    zone,
)
from .stats import (
    correlation,
    explained,
    fmt,
    longer_tail,
    mad,
    mean,
    pearson,
    quantile,
    standardized,
    std,
)
from .tokens import NAME_TOKENS, call, count_tokens, name_some, outside, shorten, within

CATEGORY_LIMIT = 50


def _step_label(seconds: float) -> str:
    units = [(31536000, "year"), (2592000, "month"), (604800, "week"), (86400, "day"), (3600, "hour"), (60, "minute"), (1, "second")]
    for size, name in units:
        if seconds >= size * 0.95:
            count = seconds / size
            nearest = round(count)
            if nearest and abs(count - nearest) < (0.06 if size >= 2592000 else 0.01) * nearest:
                return name if nearest == 1 else f"{nearest} {name}s"
            return f"{count:.3g} {name}s"
    return f"{seconds:.3g} seconds"


def _numeric_summary(values: list[float]) -> dict[str, Any]:
    ordered = sorted(values)
    q1, q3 = quantile(ordered, 0.25), quantile(ordered, 0.75)
    iqr = q3 - q1
    low_fence, high_fence = q1 - 3 * iqr, q3 + 3 * iqr
    m = mean(values)
    med = quantile(ordered, 0.5)
    s = std(values)
    skew = "symmetric"
    if s > 0 and abs(m - med) > 0.2 * s:  # said only when the mean and the longer tail are on the same side
        skew = "unclear" if (m > med) != (longer_tail(values) > 0) else "right-skewed" if m > med else "left-skewed"
    return {
        "count": len(values),
        "min": ordered[0], "p5": quantile(ordered, 0.05), "p25": q1, "median": med, "mean": m,
        "p75": q3, "p95": quantile(ordered, 0.95), "max": ordered[-1], "std": s,
        "zeros": sum(1 for v in values if v == 0), "negatives": sum(1 for v in values if v < 0),
        "outliers_low": sum(1 for v in values if v < low_fence) if iqr else 0,
        "outliers_high": sum(1 for v in values if v > high_fence) if iqr else 0,
        "high_fence": high_fence, "low_fence": low_fence,
        "integer": all(float(v).is_integer() for v in values),
        "skew": skew,
        "mad": mad(ordered),
    }


def profile_column(name: str, raw: list[Any]) -> dict[str, Any]:
    present = [v for v in raw if not is_missing(v)]
    distinct = len({str(v) for v in present})
    info: dict[str, Any] = {"name": name, "rows": len(raw), "missing": len(raw) - len(present), "distinct": distinct}
    nums, share = read_numbers(raw)
    if share >= 0.95 and not booleans(present):
        read = [v for v in nums if v is not None]
        values = [v for v in read if not math.isinf(v)]
        info["infinite"] = len(read) - len(values)
        info["bad"] = len(present) - len(read)
        if not values:
            info["kind"] = "infinite"
            return info
        info["kind"] = "numeric"
        info.update(_numeric_summary(values))
        if distinct <= 6:
            info["values"] = [(value, count / len(values)) for value, count in sorted(Counter(values).items())]
        if (info["integer"] and distinct == len(present) and len(present) > 20
                and all(b > a for a, b in itertools.pairwise(values))):
            info["kind"] = "id"
        return info
    dates, share = datetimes(raw)
    if share >= 0.95:
        moments = sorted((d for d in dates if d is not None), key=timestamp)
        info["kind"] = "datetime"
        info["min"], info["max"] = moments[0], moments[-1]
        info["bad"] = len(present) - len(moments)
        steps = spacing(moments) if len(moments) > 2 else None
        if steps:
            info["step_seconds"], info["regular"], info["gaps"] = steps.step, steps.regular, steps.gaps
        return info
    if booleans(present):
        yes = sum(1 for v in present if str(v).strip().lower() in TRUE)
        info["kind"] = "boolean"
        info["true_share"] = yes / len(present)
        return info
    texts = [str(v) for v in raw if not is_missing(v, among_words=True)]
    if not texts:
        return {"name": name, "rows": len(raw), "missing": len(raw), "kind": "empty"}
    counts = Counter(texts)
    distinct = len(counts)
    info["missing"], info["distinct"] = len(raw) - len(texts), distinct
    if distinct <= CATEGORY_LIMIT or distinct <= 0.05 * len(texts):
        info["kind"] = "categorical"
        info["top"] = [(value, n / len(texts)) for value, n in counts.most_common(8)]
        return info
    lengths = sorted(len(t) for t in texts)
    info["kind"] = "id" if distinct == len(texts) and lengths[-1] <= 64 and lengths[0] == lengths[-1] else "text"
    info["length_median"] = quantile(lengths, 0.5)
    info["length_max"] = lengths[-1]
    info["examples"] = [t[:60] for t, _ in counts.most_common(3)]
    return info


def profile_table(data: Any, *, max_correlations: int = 5, max_groups: int = 3) -> dict[str, Any]:
    """Machine-readable profile of a table."""
    columns: Columns = load_table(data)
    said = {"beside": columns.beside, "comment": columns.comment} if isinstance(columns, Table) else {"beside": {}, "comment": ""}
    if not columns:
        return {"rows": 0, "columns": [], **said}
    rows = max(len(v) for v in columns.values())
    infos = [profile_column(name, values + [None] * (rows - len(values))) for name, values in columns.items()]
    numeric = {i["name"]: numbers(columns[i["name"]])[0] for i in infos if i["kind"] == "numeric"}
    correlations = []
    names = list(numeric)[:30]
    ready = {name: standardized([v for v in numeric[name] if v is not None])
             for name in names if len(numeric[name]) >= 10 and None not in numeric[name]}
    for a_index, a in enumerate(names):
        for b in names[a_index + 1 :]:
            if a in ready and b in ready and len(numeric[a]) == len(numeric[b]):
                za, zb = ready[a], ready[b]
                r = math.nan if za is None or zb is None else correlation(za, zb)
            else:
                pairs = [(x, y) for x, y in zip(numeric[a], numeric[b]) if x is not None and y is not None]
                if len(pairs) < 10:
                    continue
                r = pearson([p[0] for p in pairs], [p[1] for p in pairs])
            if not math.isnan(r):
                correlations.append((a, b, r))
    correlations.sort(key=lambda item: -abs(item[2]))
    clear = min(max_correlations, sum(abs(r) >= 0.5 for _, _, r in correlations))
    groups = []
    categorical = {i["name"]: i["kind"] == "categorical" for i in infos
                   if i["kind"] in ("categorical", "boolean") and 2 <= i["distinct"] <= 12}
    for cat, words in categorical.items():
        for num, values in numeric.items():
            buckets: dict[str, list[float]] = {}
            for group, value in zip(columns[cat], values):
                if value is None or is_missing(group, among_words=words):
                    continue
                buckets.setdefault(str(group), []).append(value)
            if len(buckets) < 2 or sum(map(len, buckets.values())) < 10:
                continue
            eta2, beyond_chance = explained(list(buckets.values()))
            if beyond_chance >= 0.1:
                means = sorted(((group, mean(b), len(b)) for group, b in buckets.items()), key=lambda x: -x[1])
                groups.append({"by": cat, "value": num, "eta2": eta2, "means": means})
    groups.sort(key=lambda g: -g["eta2"])
    signature = Counter(tuple(str(columns[name][i]) if i < len(columns[name]) else "" for name in columns)
                        for i in range(rows))
    duplicates = sum(count - 1 for count in signature.values() if count > 1)
    examples = _examples(columns, infos, rows)
    return {
        "rows": rows,
        "columns": infos,
        **said,
        "duplicates": duplicates,
        "correlations": correlations[:clear],
        "other_correlations": correlations[clear:],
        "groups": groups[:max_groups],
        "examples": examples,
    }


def _examples(columns: Columns, infos: list[dict[str, Any]], rows: int) -> list[tuple[str, dict[str, Any]]]:
    if rows == 0:
        return []
    picks: list[tuple[str, int]] = [("first row", 0)]
    numeric = [i for i in infos if i["kind"] == "numeric" and i.get("std")]
    if numeric:
        key = max(numeric, key=lambda i: i["std"] / (abs(i["mean"]) + 1e-9))["name"]
        values = numbers(columns[key])[0]
        indexed = [(v, i) for i, v in enumerate(values) if v is not None]
        if indexed:
            picks.append((f"highest {key}", max(indexed)[1]))
            picks.append((f"lowest {key}", min(indexed)[1]))
    if rows > 1:
        picks.append(("last row", rows - 1))
    seen = set()
    out = []
    for which, index in picks:
        if index in seen:
            continue
        seen.add(index)
        out.append((which, {name: columns[name][index] if index < len(columns[name]) else None for name in columns}))
    return out


def _value(value: Any) -> str:
    if isinstance(value, datetime):
        return label(value)
    if isinstance(value, float):
        return fmt(value)
    return _short(value)


def _short(value: Any, limit: int = 60) -> str:
    """One line of text, cut when it is long."""
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _percent(share: float) -> str:
    """A whole percentage that says 0% only for none and 100% only for all."""
    text = f"{share:.0%}"
    return ">99%" if text == "100%" and share < 1 else "<1%" if text == "0%" and share > 0 else text


def column_line(info: dict[str, Any], name: str | None = None) -> str:
    """One column in one line. ``name`` is what the digest calls it, if not by its own name."""
    name, kind = shorten(info["name"]) if name is None else name, info["kind"]
    missing = ""
    if info.get("missing"):
        share = info["missing"] / info["rows"]
        missing = f", {info['missing']} missing ({share:.2%})" if share < 0.01 else f", {min(share, 0.999):.1%} missing"
    if kind == "numeric":
        parts = [f"min {fmt(info['min'])}", f"p25 {fmt(info['p25'])}", f"median {fmt(info['median'])}",
                 f"p75 {fmt(info['p75'])}", f"max {fmt(info['max'])}", f"mean {fmt(info['mean'])}", f"std {fmt(info['std'])}"]
        if info.get("values"):
            listed = ", ".join(f"{fmt(v)} ({_percent(share)})" for v, share in info["values"])
            parts = [f"only {len(info['values'])} values: {listed}", *parts[-2:]]
        extra = []
        if info["outliers_high"]:
            extra.append(f"{info['outliers_high']} far above {fmt(info['high_fence'])}")
        if info["outliers_low"]:
            extra.append(f"{info['outliers_low']} far below {fmt(info['low_fence'])}")
        if info["negatives"]:
            extra.append(f"{info['negatives']} negative")
        if info["zeros"] > 0.05 * info["count"]:
            extra.append(f"{_percent(info['zeros'] / info['count'])} zeros")
        if info["skew"].endswith("skewed"):
            extra.append(info["skew"])
        if info["infinite"]:
            extra.append(f"{info['infinite']} infinite")
        if info["bad"]:
            extra.append("1 not a number" if info["bad"] == 1 else f"{info['bad']} not numbers")
        unit = "integer" if info["integer"] else "numeric"
        return f"- {name} ({unit}{missing}): {', '.join(parts)}" + (f"; {', '.join(extra)}" if extra else "")
    if kind == "categorical":
        top = ", ".join(f"{_short(value)} {_percent(share)}" for value, share in info["top"][:5])
        more = f", +{info['distinct'] - 5} more" if info["distinct"] > 5 else ""
        return f"- {name} (category, {info['distinct']} values{missing}): {top}{more}"
    if kind == "datetime":
        span = f"{label(info['min'])} to {label(info['max'])}{zone(info['min'])}"
        step = ""
        present = info["rows"] - info["missing"]
        if info["distinct"] < present / 2:
            step = f", {info['distinct']} distinct values, about {present / info['distinct']:.0f} rows each"
        elif "step_seconds" in info:
            step = f", every {_step_label(info['step_seconds'])}" + ("" if info.get("regular") else " (irregular)")
            if info.get("gaps"):
                step += f", {info['gaps']} gaps"
        if info["bad"]:
            step += "; 1 not a date" if info["bad"] == 1 else f"; {info['bad']} not dates"
        return f"- {name} (date/time{missing}): {span}{step}"
    if kind == "boolean":
        return f"- {name} (yes/no{missing}): {_percent(info['true_share'])} yes"
    if kind == "infinite":
        return f"- {name} (numeric{missing}): all {info['infinite']} values infinite"
    if kind == "id":
        return f"- {name} (identifier, {info['distinct']} unique{missing})"
    if kind == "text":
        examples = "; ".join(f'"{_short(e)}"' for e in info["examples"][:2])
        return f"- {name} (text, {info['distinct']} distinct{missing}, median length {fmt(info['length_median'])}): e.g. {examples}"
    return f"- {name} (empty)"


def _heading(profile: dict[str, Any], budget: float, name: str) -> str:
    """The first line. In a small budget the name gets shorter, and the duplicate rows go."""
    said = [": empty."]
    if profile["columns"]:
        size = f": {profile['rows']:,} rows x {len(profile['columns'])} columns"
        said = [f"{size} ({profile['duplicates']:,} duplicate rows)."] * bool(profile["duplicates"]) + [f"{size}."]
    for rest in said:
        line = shorten(name, min(NAME_TOKENS, budget / 4, budget - count_tokens(rest))) + rest
        if count_tokens(line) <= budget:
            break
    return line


def _others(title: str, pairs: Sequence[tuple[str, str, float]], names: dict[str, str], room: float) -> str:
    """The correlations that got no line of their own, the strongest first, as many as ``room`` tokens can hold."""
    def line(listed: int) -> str:
        partners: dict[str, list[str]] = {}
        for a, b, r in pairs[:listed]:
            partners.setdefault(names[str(a)], []).append(f"{names[str(b)]} {round(r, 2) + 0.0:.2f}")
        told = [f"{a} with {', '.join(rest)}" for a, rest in partners.items()]
        return f"{title}: {'; '.join([*told, *['all others weaker'] * (listed < len(pairs))])}"

    fits, beyond = 0, len(pairs) + 1
    while beyond - fits > 1:
        middle = (fits + beyond) // 2
        if count_tokens(line(middle)) <= room:
            fits = middle
        else:
            beyond = middle
    return line(fits) if fits else ""


def render_table(profile: dict[str, Any], budget: int = 800, name: str = "Table") -> str:
    """Text digest in at most ``budget`` tokens, the name and the first line included. When not even the first line
    fits, it is returned with a ``BudgetWarning``."""
    head = _heading(profile, budget, name)
    lines = [head]
    used = count_tokens(head)

    def add(line: str, limit: float, place: int | None = None) -> bool:
        nonlocal used
        cost = count_tokens(line) + 1  # the line break before it
        if used + cost > limit:
            return False
        lines.insert(len(lines) if place is None else place, line)
        used += cost
        return True

    for line in outside(profile.get("beside", {}), profile.get("comment", ""), 0.12 * budget):
        add(line, budget)
    above = len(lines)
    names = call(info["name"] for info in profile["columns"])
    skipped = []
    for info in profile["columns"]:
        line = column_line(info, names[str(info["name"])])
        if not add(line if len(lines) > above else f"Columns:\n{line}", 0.75 * budget):
            skipped.append(names[str(info["name"])])
    if skipped:
        line = f"- {len(skipped)} more column{'s' * (len(skipped) > 1)}" if len(lines) > above else "Columns"
        listed = name_some(skipped, 0.9 * budget - used - count_tokens(line) - 2)
        if listed:
            add(f"{line}: {listed}", budget)
        elif len(lines) > above:
            add(f"{line}.", budget)
    extra: list[str] = []
    for a, b, r in profile.get("correlations", ()):
        strength = "strong" if abs(r) >= 0.8 else "moderate"
        extra.append(f"- {names[str(a)]} and {names[str(b)]}: r = {r:.2f} ({strength} {'positive' if r > 0 else 'negative'})")
    for group in profile.get("groups", ()):
        means = ", ".join(f"{_short(member)} {fmt(m)}" for member, m, _ in group["means"][:6])
        value, by = names[str(group["value"])], names[str(group["by"])]
        extra.append(f"- {value} by {by}: {means} ({by} explains {_percent(group['eta2'])} of the variance)")
    if extra and add(f"Relationships:\n{extra[0]}", budget):
        for line in extra[1:]:
            if not add(line, budget):
                break
    place = len(lines)
    for which, row in profile.get("examples", ()):
        side, _, column = which.partition(" ")
        what = f"{side} {names[column]}" if side in ("highest", "lowest") else which
        line = f"Example ({what}): " + ", ".join(f"{names[str(k)]}={_value(v)}" for k, v in row.items())
        if not add(line if len(line) <= 300 else line[:297] + "...", budget):
            break
        if which == "first row":
            title = "- other correlations" if extra else "Relationships:\n- correlations"
            others = _others(title, profile.get("other_correlations", ()), names, budget - used - 1)
            if others:
                add(others, budget, place)
    return within("\n".join(lines), budget)


def digest_table(data: Any, budget: int = 800, name: str = "Table") -> str:
    """Profile a table and describe it in at most ``budget`` tokens, its name included."""
    return render_table(profile_table(data), budget, name)
