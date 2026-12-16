"""Profiling a table: one summary per column, relationships between columns, example rows."""

from __future__ import annotations

import itertools
import math
from collections import Counter
from datetime import datetime
from typing import Any

from .load import Columns, booleans, datetimes, is_missing, load_table, numbers, timestamp
from .stats import fmt, mad, mean, pearson, quantile, std

CATEGORY_LIMIT = 50


def _step_label(seconds: float) -> str:
    units = [(31536000, "year"), (2592000, "month"), (604800, "week"), (86400, "day"), (3600, "hour"), (60, "minute"), (1, "second")]
    for size, name in units:
        if seconds >= size * 0.95:
            count = seconds / size
            return name if abs(count - 1) < 0.06 else f"{count:.3g} {name}s"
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
    if s > 0 and abs(m - med) > 0.2 * s:
        skew = "right-skewed" if m > med else "left-skewed"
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
    total = len(raw)
    missing = sum(1 for v in raw if is_missing(v))
    present = [v for v in raw if not is_missing(v)]
    info: dict[str, Any] = {"name": name, "rows": total, "missing": missing}
    if not present:
        info["kind"] = "empty"
        return info
    distinct = len({str(v) for v in present})
    info["distinct"] = distinct
    nums, share = numbers(raw)
    if share >= 0.95 and not booleans(present):
        values = [v for v in nums if v is not None]
        info["kind"] = "numeric"
        info.update(_numeric_summary(values))
        if distinct <= 6:
            counts = Counter(values)
            info["values"] = [(value, count / len(values)) for value, count in sorted(counts.items())]
        info["bad"] = len(present) - len(values)
        if info["integer"] and distinct == len(present) and len(present) > 20:
            ordered = [v for v in nums if v is not None]
            if all(b > a for a, b in itertools.pairwise(ordered)):
                info["kind"] = "id"
        return info
    dates, share = datetimes(raw)
    if share >= 0.95:
        stamps = sorted(timestamp(d) for d in dates if d is not None)
        info["kind"] = "datetime"
        first = min(d for d in dates if d is not None)
        last = max(d for d in dates if d is not None)
        info["min"], info["max"] = first, last
        if len(stamps) > 2:
            steps = Counter(round(b - a, 3) for a, b in itertools.pairwise(stamps) if b > a)
            if steps:
                step, count = steps.most_common(1)[0]
                info["step_seconds"] = step
                info["regular"] = count >= 0.8 * (len(stamps) - 1)
                info["gaps"] = sum(1 for a, b in itertools.pairwise(stamps) if b - a > 1.5 * step)
        return info
    if booleans(present):
        counts = Counter(str(v).strip().lower() in ("true", "yes", "y", "t", "tak", "1") for v in present)
        info["kind"] = "boolean"
        info["true_share"] = counts[True] / len(present)
        return info
    texts = [str(v) for v in present]
    counts = Counter(texts)
    if distinct <= CATEGORY_LIMIT or distinct <= 0.05 * len(present):
        info["kind"] = "categorical"
        info["top"] = [(value, n / len(present)) for value, n in counts.most_common(8)]
        return info
    lengths = sorted(len(t) for t in texts)
    info["kind"] = "id" if distinct == len(present) and lengths[-1] <= 64 and lengths[0] == lengths[-1] else "text"
    info["length_median"] = quantile(lengths, 0.5)
    info["length_max"] = lengths[-1]
    info["examples"] = [t[:60] for t, _ in counts.most_common(3)]
    return info


def profile_table(data: Any, *, max_correlations: int = 5, max_groups: int = 3) -> dict[str, Any]:
    """Machine-readable profile of a table."""
    columns: Columns = load_table(data)
    if not columns:
        return {"rows": 0, "columns": []}
    rows = max(len(v) for v in columns.values())
    infos = [profile_column(name, values + [None] * (rows - len(values))) for name, values in columns.items()]
    numeric = {i["name"]: numbers(columns[i["name"]])[0] for i in infos if i["kind"] == "numeric"}
    correlations = []
    names = list(numeric)[:30]
    for a_index, a in enumerate(names):
        for b in names[a_index + 1 :]:
            pairs = [(x, y) for x, y in zip(numeric[a], numeric[b]) if x is not None and y is not None]
            if len(pairs) < 10:
                continue
            r = pearson([p[0] for p in pairs], [p[1] for p in pairs])
            if not math.isnan(r) and abs(r) >= 0.5:
                correlations.append((a, b, r))
    correlations.sort(key=lambda item: -abs(item[2]))
    groups = []
    categorical = [i["name"] for i in infos if i["kind"] in ("categorical", "boolean") and 2 <= i.get("distinct", 0) <= 12]
    for cat in categorical:
        for num, values in numeric.items():
            buckets: dict[str, list[float]] = {}
            for label, value in zip(columns[cat], values):
                if value is None or is_missing(label):
                    continue
                buckets.setdefault(str(label), []).append(value)
            all_values = [v for b in buckets.values() for v in b]
            if len(buckets) < 2 or len(all_values) < 10:
                continue
            grand = mean(all_values)
            total = math.fsum((v - grand) ** 2 for v in all_values)
            if total == 0:
                continue
            between = math.fsum(len(b) * (mean(b) - grand) ** 2 for b in buckets.values())
            eta2 = between / total
            if eta2 >= 0.1:
                means = sorted(((label, mean(b), len(b)) for label, b in buckets.items()), key=lambda x: -x[1])
                groups.append({"by": cat, "value": num, "eta2": eta2, "means": means})
    groups.sort(key=lambda g: -g["eta2"])
    signature = Counter(tuple(str(columns[name][i]) if i < len(columns[name]) else "" for name in columns)
                        for i in range(rows))
    duplicates = sum(count - 1 for count in signature.values() if count > 1)
    examples = _examples(columns, infos, rows)
    return {
        "rows": rows,
        "columns": infos,
        "duplicates": duplicates,
        "correlations": correlations[:max_correlations],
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
    for label, index in picks:
        if index in seen:
            continue
        seen.add(index)
        out.append((label, {name: columns[name][index] if index < len(columns[name]) else None for name in columns}))
    return out


def _value(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat(sep=" ", timespec="minutes") if (value.hour or value.minute) else value.date().isoformat()
    if isinstance(value, float):
        return fmt(value)
    return str(value)


def column_line(info: dict[str, Any]) -> str:
    name, kind = info["name"], info["kind"]
    missing = ""
    if info.get("missing"):
        share = info["missing"] / info["rows"]
        missing = f", {info['missing']} missing ({share:.2%})" if share < 0.01 else f", {share:.1%} missing"
    if kind == "numeric":
        parts = [f"min {fmt(info['min'])}", f"p25 {fmt(info['p25'])}", f"median {fmt(info['median'])}",
                 f"mean {fmt(info['mean'])}", f"p75 {fmt(info['p75'])}", f"max {fmt(info['max'])}"]
        if info.get("values"):
            listed = ", ".join(f"{fmt(v)} ({share:.0%})" for v, share in info["values"])
            parts = [f"only {len(info['values'])} values: {listed}", f"mean {fmt(info['mean'])}"]
        extra = []
        if info["outliers_high"]:
            extra.append(f"{info['outliers_high']} far above {fmt(info['high_fence'])}")
        if info["outliers_low"]:
            extra.append(f"{info['outliers_low']} far below {fmt(info['low_fence'])}")
        if info["negatives"]:
            extra.append(f"{info['negatives']} negative")
        if info["zeros"] > 0.05 * info["count"]:
            extra.append(f"{info['zeros'] / info['count']:.0%} zeros")
        if info["skew"] != "symmetric":
            extra.append(info["skew"])
        label = "integer" if info["integer"] else "numeric"
        return f"- {name} ({label}{missing}): {', '.join(parts)}" + (f"; {', '.join(extra)}" if extra else "")
    if kind == "categorical":
        top = ", ".join(f"{value} {share:.0%}" for value, share in info["top"][:5])
        more = f", +{info['distinct'] - 5} more" if info["distinct"] > 5 else ""
        return f"- {name} (category, {info['distinct']} values{missing}): {top}{more}"
    if kind == "datetime":
        span = f"{_value(info['min'])} to {_value(info['max'])}"
        step = ""
        present = info["rows"] - info["missing"]
        if info["distinct"] < present / 2:
            step = f", {info['distinct']} distinct values, about {present / info['distinct']:.0f} rows each"
        elif "step_seconds" in info:
            step = f", every {_step_label(info['step_seconds'])}" + ("" if info.get("regular") else " (irregular)")
            if info.get("gaps"):
                step += f", {info['gaps']} gaps"
        return f"- {name} (date/time{missing}): {span}{step}"
    if kind == "boolean":
        return f"- {name} (yes/no{missing}): {info['true_share']:.0%} yes"
    if kind == "id":
        return f"- {name} (identifier, {info['distinct']} unique{missing})"
    if kind == "text":
        examples = "; ".join(f'"{e}"' for e in info["examples"][:2])
        return f"- {name} (text, {info['distinct']} distinct{missing}, median length {fmt(info['length_median'])}): e.g. {examples}"
    return f"- {name} (empty)"


def render_table(profile: dict[str, Any], budget: int = 800, name: str = "Table") -> str:
    """Text digest within about ``budget`` tokens (1 token is counted as 4 characters)."""
    limit = budget * 4
    if not profile["columns"]:
        return f"{name}: empty."
    head = f"{name}: {profile['rows']:,} rows x {len(profile['columns'])} columns"
    if profile["duplicates"]:
        head += f" ({profile['duplicates']:,} duplicate rows)"
    lines = [head + ".", "Columns:"]
    used = sum(len(line) + 1 for line in lines)
    skipped = []
    for info in profile["columns"]:
        line = column_line(info)
        if used + len(line) + 1 > limit * 0.75:
            skipped.append(info["name"])
            continue
        lines.append(line)
        used += len(line) + 1
    if skipped:
        line = f"- {len(skipped)} more columns: {', '.join(skipped)}"
        lines.append(line[: max(40, int(limit * 0.9) - used)])
        used += len(lines[-1]) + 1
    extra: list[str] = []
    for a, b, r in profile["correlations"]:
        strength = "strong" if abs(r) >= 0.8 else "moderate"
        extra.append(f"- {a} and {b}: r = {r:.2f} ({strength} {'positive' if r > 0 else 'negative'})")
    for group in profile["groups"]:
        means = ", ".join(f"{label} {fmt(m)}" for label, m, _ in group["means"][:6])
        extra.append(f"- {group['value']} by {group['by']}: {means} ({group['by']} explains {group['eta2']:.0%} of the variance)")
    if extra:
        candidate = ["Relationships:", *extra]
        for line in candidate:
            if used + len(line) + 1 > limit:
                break
            lines.append(line)
            used += len(line) + 1
    for label, row in profile["examples"]:
        line = f"Example ({label}): " + ", ".join(f"{k}={_value(v)}" for k, v in row.items())
        if len(line) > 300:
            line = line[:297] + "..."
        if used + len(line) + 1 > limit:
            break
        lines.append(line)
        used += len(line) + 1
    return "\n".join(lines)


def digest_table(data: Any, budget: int = 800, name: str = "Table") -> str:
    """Profile a table and describe it in about ``budget`` tokens."""
    return render_table(profile_table(data), budget, name)
