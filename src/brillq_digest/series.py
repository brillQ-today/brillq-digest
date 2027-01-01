"""Profiling a time series: level, trend, seasonality, shifts, anomalies, recent change, shape."""

from __future__ import annotations

import math
from bisect import bisect_left, insort
from collections.abc import Sequence
from datetime import datetime
from itertools import accumulate, pairwise
from typing import Any

from .load import (
    Columns,
    Table,
    datetimes,
    is_missing,
    label,
    load_table,
    numbers,
    spacing,
    timestamp,
    zone,
)
from .stats import (
    best_period,
    fmt,
    level_shifts,
    mad,
    mean,
    quantile,
    rdp,
    std,
    theil_sen,
    usual_distance,
)
from .tokens import NAME_TOKENS, call, count_tokens, name_some, outside, shorten, within

LEAST = 200  # tokens in which one of several series is told
_SEASONS = {  # step in seconds -> candidate periods (in steps) and their names
    60: [(60, "hour"), (1440, "day")],
    300: [(12, "hour"), (288, "day"), (2016, "week")],
    900: [(4, "hour"), (96, "day"), (672, "week")],
    1800: [(48, "day"), (336, "week")],
    3600: [(24, "day"), (168, "week")],
    86400: [(7, "week"), (30, "month"), (365, "year")],
    604800: [(4, "month"), (52, "year")],
    2592000: [(12, "year")],
}


def _label(moment: datetime | None, index: int) -> str:
    return f"#{index}" if moment is None else label(moment)


def _rolling_median(values: Sequence[float], window: int) -> list[float]:
    half = window // 2
    inside = sorted(values[:half])
    out = []
    for i in range(len(values)):
        if i + half < len(values):
            insort(inside, values[i + half])
        if i > half:
            del inside[bisect_left(inside, values[i - half - 1])]
        out.append(quantile(inside, 0.5))
    return out


def _change(after: float, before: float, scale: float) -> float:
    """Relative change; not a number from a level that is zero apart from rounding."""
    return (after - before) / abs(before) if abs(before) > 1e-9 * scale else math.nan


def _level(values: Sequence[float]) -> float:
    """The mean, with values far from the median pulled in."""
    ordered = sorted(values)
    median = quantile(ordered, 0.5)
    reach = 4 * 1.4826 * mad(ordered)
    return mean([min(max(v, median - reach), median + reach) for v in values])


def _sharpen(values: Sequence[float], index: int, reach: int, span: int) -> int:
    """The split within ``reach`` of ``index`` that best divides the values around it into two levels."""
    start, end = max(0, index - span), min(len(values), index + span)
    sums = [0.0, *accumulate(values[start:end])]
    n = end - start

    def between(cut: int) -> float:
        left = cut - start
        return (sums[left] / left - (sums[n] - sums[left]) / (n - left)) ** 2 * left * (n - left)

    return max(range(max(start + 1, index - reach), min(end - 1, index + reach) + 1), key=between)


def _without_season(values: Sequence[float], positions: Sequence[int], period: int) -> list[float]:
    """The values without what is usual at their place in the cycle: the median over all cycles of the distance
    from the mean of one whole cycle around the point, which neither a trend nor a change of level distorts."""
    sums = [0.0, *accumulate(values)]
    phases: dict[int, list[float]] = {}
    for position, value in zip(positions, values):
        start = max(positions[0], min(position - period // 2, positions[-1] + 1 - period))
        a, b = bisect_left(positions, start), bisect_left(positions, start + period)
        phases.setdefault(position % period, []).append(value - (sums[b] - sums[a]) / (b - a))
    usual = {phase: quantile(sorted(apart), 0.5) for phase, apart in phases.items()}
    middle = mean(list(usual.values()))
    return [value - usual[position % period] + middle for position, value in zip(positions, values)]


def _anomalies(values: Sequence[float], near: int, size: float) -> list[tuple[int, float, int]]:
    """Points at least five robust standard deviations away from the median of the points around them, the
    farthest first. The window is a tenth of the series (13 to 10,000 points), because the median of a narrower
    one follows an unusual stretch. Points within ``near`` of each other are one event, told by its farthest
    point: its index, z-score and size. A point near an end has the window on one side only, so that it is
    measured by how far the others are from the window on that side of them. The turn of a smooth curve is no
    anomaly: what the values usually move from one point to the next is taken for usual too. ``size`` is how large
    the values were before the trend was taken out: what is tiny next to it is rounding."""
    n, half = len(values), max(6, min(len(values) // 20, 5000))
    middles = _rolling_median(values, 2 * half + 1)
    rounding = 1e-9 * size
    move = 1.4826 / math.sqrt(2) * quantile(sorted(abs(b - a) for a, b in pairwise(values)), 0.5)
    scores = [0.0] * n
    for ahead, judged in ((0, range(half, n - half)), (half, range(half)), (-half, range(n - half, n))):
        apart = {i: values[i] - middles[i + ahead] for i in range(max(half - ahead, 0), min(n - half - ahead, n))}
        center = quantile(sorted(apart.values()), 0.5)
        apart = {i: a - center if abs(a - center) > rounding else 0.0 for i, a in apart.items()}
        spread = max(usual_distance(list(apart.values())), move)
        for i in judged:
            scores[i] = apart[i] / spread if spread > rounding else 0.0
    events: list[list[int]] = []
    for i, z in enumerate(scores):
        if abs(z) >= 5:
            if events and i - events[-1][-1] <= near:
                events[-1].append(i)
            else:
                events.append([i])
    strongest = [(max(event, key=lambda i: abs(scores[i])), len(event)) for event in events]
    return sorted(((i, scores[i], size) for i, size in strongest), key=lambda e: -abs(e[1]))


def profile_series(
    values: Sequence[Any],
    times: Sequence[Any] | None = None,
    *,
    name: str = "series",
    key_points: int = 12,
) -> dict[str, Any]:
    """Machine-readable profile of one series. ``times`` are datetimes or date strings."""
    parsed, _ = numbers(list(values))
    ts: list[datetime] = []
    if times is None:
        ys = [v for v in parsed if v is not None]
    else:
        times = list(times)
        if len(times) != len(parsed):
            raise ValueError(f"{name}: {len(parsed)} values but {len(times)} times")
        moments, readable = datetimes(times)
        written = next((t for t in times if not is_missing(t)), None)
        if not readable and written is not None:
            raise ValueError(f"the times hold no dates that can be read (the first is {str(written)[:40]!r})")
        pairs = sorted(((m, v) for m, v in zip(moments, parsed) if m is not None and v is not None),
                       key=lambda p: timestamp(p[0]))
        ts, ys = [m for m, _ in pairs], [v for _, v in pairs]
    n = len(ys)
    missing = len(parsed) - n
    out: dict[str, Any] = {"name": name, "points": n, "missing": missing}
    if n == 0:
        return out
    has_time = bool(ts)
    xs = [timestamp(m) for m in ts] if has_time else [float(i) for i in range(n)]
    ordered = sorted(ys)
    imax = max(range(n), key=lambda i: ys[i])
    imin = min(range(n), key=lambda i: ys[i])
    out.update({
        "start": ts[0] if has_time else None, "end": ts[-1] if has_time else None,
        "first": ys[0], "last": ys[-1], "mean": mean(ys), "median": quantile(ordered, 0.5), "std": std(ys),
        "min": ys[imin], "min_at": _label(ts[imin] if has_time else None, imin),
        "max": ys[imax], "max_at": _label(ts[imax] if has_time else None, imax),
    })
    size = max(map(abs, ys))
    steps = spacing(ts) if has_time and n > 2 else None
    step = None  # seconds between points, when one point follows another at a regular pace
    if steps:
        out["step_seconds"], out["regular"] = steps.step, steps.regular
        out["gaps"], out["gap_points"], out["repeated_times"] = steps.gaps, steps.gap_points, steps.repeated
        if steps.regular and not steps.repeated:
            step = steps.step
    if n >= 3:
        per_step = theil_sen(list(range(n)), ys) if not has_time else theil_sen(xs, ys)
        tenth = max(1, n // 10)
        head, tail = mean(ys[:tenth]), mean(ys[-tenth:])
        spread = out["std"] or 1.0
        total_move = per_step * ((xs[-1] - xs[0]) if has_time else (n - 1))
        direction = "flat"
        if abs(total_move) > 0.5 * spread:
            direction = "rising" if total_move > 0 else "falling"
        out["trend"] = {
            "direction": direction,
            "per_day": per_step * 86400 if has_time else None,
            "per_step": per_step if not has_time else None,
            "head_mean": head, "tail_mean": tail, "change": _change(tail, head, size),
        }
    if n >= 16:
        candidates = None
        names: dict[int, str] = {}
        if step is not None:
            options = min(_SEASONS.items(), key=lambda kv: abs(math.log(kv[0] / step)))
            if abs(math.log(options[0] / step)) < 0.2:
                candidates = [p for p, _ in options[1] if p * 2 < n]
                names = dict(options[1])
        if candidates is None:  # looked for in the latest points of a long series, then checked on all
            recent_ys = ys[-3000:]
            likely = best_period(recent_ys, list(range(2, min(len(recent_ys) // 3, 400) + 1)))
            candidates = [likely[0]] if likely else []
        if candidates:
            found = best_period(ys, candidates)
            if found:
                out["season"] = {"period": found[0], "strength": found[1], "name": names.get(found[0])}
    smooth: list[float] = ys
    if n >= 20:
        period = out.get("season", {}).get("period")
        adjusted = list(ys)
        positions = steps.positions if steps and step else list(range(n))
        if period:
            adjusted = _without_season(ys, positions, period)
        adj_sorted = sorted(adjusted)
        center0 = quantile(adj_sorted, 0.5)
        scale0 = 1.4826 * mad(adj_sorted) or std(adjusted) or 1.0
        clipped = [min(max(v, center0 - 4 * scale0), center0 + 4 * scale0) for v in adjusted]
        width = max(10, period or 0, n // 20)  # a lasting shift shows in many points, above all when it is small
        work, factor = clipped, 1
        if n > 4000:
            factor = math.ceil(n / 2000)
            work = [mean(clipped[i : i + factor]) for i in range(0, n, factor)]
            width = max(5, width // factor)
        shifts = []
        for cut in level_shifts(work, width):
            idx = min(n - 1, cut * factor)
            span = width * factor
            idx = _sharpen(clipped, idx, max(width // 2, 2) * factor, span)
            before = _level(adjusted[max(0, idx - span) : idx])
            after = _level(adjusted[idx : idx + span])
            shifts.append({"at": _label(ts[idx] if has_time else None, idx), "before": before, "after": after})
        out["shifts"] = shifts
        window = max(5, min((period or 12) + 1, 51))
        smooth = _rolling_median(ys, window)
        # what is usual at this hour or in this month is no anomaly, and neither is the trend; three rounds are
        # needed to know the usual
        known = adjusted if period and positions[-1] >= 3 * period - 1 else ys
        strange = _anomalies([y - per_step * (x - xs[0]) for x, y in zip(xs, known)], window // 2, size)
        out["anomalies"] = [{"at": _label(ts[i] if has_time else None, i), "value": ys[i], "z": z, "points": points}
                            for i, z, points in strange[:6]]
        out["anomaly_count"] = len(strange)
        recent = max(5, n // 10)
        if out.get("season"):
            recent = max(recent, out["season"]["period"])
        if 2 * recent <= n:
            now, before = mean(ys[-recent:]), mean(ys[-2 * recent : -recent])
            out["recent"] = {"points": recent, "mean": now, "before": before,
                             "change": _change(now, before, size)}
    if n >= 3:
        sample = list(range(n)) if n <= 5000 else list(range(0, n, math.ceil(n / 5000)))
        keep = rdp([(xs[i], smooth[i]) for i in sample], key_points)
        out["shape"] = [(_label(ts[sample[k]] if has_time else None, sample[k]), smooth[sample[k]]) for k in keep]
        out["shape_smoothed"] = smooth is not ys
    return out


def _period_text(season: dict[str, Any], step: float | None) -> str:
    period = season["period"]
    if season.get("name"):
        return f"every {period} points (one {season['name']})"
    if step:
        return f"every {period} points ({fmt(period * step / 3600)} hours)"
    return f"every {period} points"


def _lines(profile: dict[str, Any], name: str, brevity: int = 0) -> list[str]:
    """The lines of the digest, the most important first. With more ``brevity`` the shape gets fewer points and
    then goes, fewer of the anomalies are listed, the recent change goes and the level loses its places."""
    n = profile["points"]
    head = f"Series {name}: {n:,} points"
    if profile.get("start") is not None:
        head += f", {_label(profile['start'], 0)} to {_label(profile['end'], n - 1)}{zone(profile['start'])}"
    if profile.get("step_seconds"):
        from .table import _step_label

        head += f", every {_step_label(profile['step_seconds'])}" + ("" if profile["regular"] else " (irregular)")
        if profile.get("gaps"):
            head += f", {profile['gaps']} gaps ({profile['gap_points']} points missing)"
    if profile.get("repeated_times"):
        head += f", {profile['repeated_times']} repeated times"
    if profile.get("missing"):
        head += f", {profile['missing']} rows without a number" + (" or a date" if profile["start"] is not None else "")
    lines = [head + "."]
    if brevity < 6:
        lines.append(
            f"Level: mean {fmt(profile['mean'])}, median {fmt(profile['median'])}, std {fmt(profile['std'])}; "
            f"min {fmt(profile['min'])} at {profile['min_at']}; max {fmt(profile['max'])} at {profile['max_at']}; "
            f"first {fmt(profile['first'])}, last {fmt(profile['last'])}."
        )
    else:
        lines.append(f"Level: mean {fmt(profile['mean'])}, min {fmt(profile['min'])}, max {fmt(profile['max'])}.")
    trend = profile.get("trend")
    if trend:
        rate = (f"{fmt(trend['per_day'])} per day" if trend["per_day"] is not None
                else f"{fmt(trend['per_step'])} per point")
        change = "" if math.isnan(trend["change"]) else f", last tenth vs first tenth {trend['change']:+.1%}"
        lines.append(f"Trend: {trend['direction']} (robust slope {rate}{change}).")
    if profile.get("season"):
        season = profile["season"]
        step = profile.get("step_seconds") if profile.get("regular") and not profile["repeated_times"] else None
        lines.append(f"Seasonality: repeats {_period_text(season, step)}, "
                     f"autocorrelation {season['strength']:.2f}.")
    if profile.get("shifts"):
        text = "; ".join(f"at {s['at']} {fmt(s['before'])} -> {fmt(s['after'])}" for s in profile["shifts"])
        lines.append(f"Level shifts: {text}.")
    if profile.get("anomalies"):
        listed = profile["anomalies"][:6 if brevity < 4 else 3 if brevity < 6 else 1]
        text = "; ".join(f"{a['at']} {fmt(a['value'])} (z {a['z']:+.1f})" for a in listed)
        more = profile["anomaly_count"] - len(listed)
        lines.append(f"Anomalies: {text}" + (f"; {more} more" if more > 0 else "") + ".")
    elif "anomalies" in profile:
        lines.append("Anomalies: none (robust z-score 5 or more).")
    if profile.get("recent") and brevity < 5:
        r = profile["recent"]
        change = "" if math.isnan(r["change"]) else f" ({r['change']:+.1%})"
        lines.append(f"Recent: last {r['points']} points mean {fmt(r['mean'])} vs {fmt(r['before'])} before{change}.")
    shape = profile.get("shape")
    if shape and brevity < 3:
        for _ in range(brevity):  # every second point, and always the last
            shape = [*shape[:-1:2], shape[-1]] if len(shape) > 4 else shape
        title = "Shape of the rolling median" if profile.get("shape_smoothed") else "Shape"
        lines.append(f"{title} ({len(shape)} key points): " + ", ".join(f"{at} {fmt(value)}" for at, value in shape) + ".")
    return lines


def _told(profile: dict[str, Any], budget: float, name: str) -> str:
    """As much detail as the budget can hold. At the least, how many points the series has."""
    name = shorten(name, min(NAME_TOKENS, budget / 4))
    size = ": no numeric values."
    if profile["points"]:
        size = f": {profile['points']:,} points."
        for brevity in range(7):
            text = "\n".join(_lines(profile, name, brevity))
            if count_tokens(text) <= budget:
                return text
        while "\n" in text:
            text = text.rpartition("\n")[0]
            if count_tokens(text) <= budget:
                return text
    return f"Series {shorten(name, budget - count_tokens('Series' + size))}{size}"


def render_series(profile: dict[str, Any], budget: int = 500) -> str:
    """Text digest in at most ``budget`` tokens, the name included: as much detail as they can hold. When not even
    the shortest text fits, it is returned with a ``BudgetWarning``."""
    return within(_told(profile, budget, profile["name"]), budget)


def render_several(profiles: Sequence[dict[str, Any]], budget: int = 800, columns: Columns | None = None) -> str:
    """Several series in one budget. Those that it has no room for are named. ``columns`` is the table that they
    come from: what it says next to its rows is told first."""
    if not profiles:
        return within("No numeric columns to describe.", budget)
    begin = ["\n".join(outside(columns.beside, columns.comment, 0.12 * budget))] if isinstance(columns, Table) else []
    names = call(p["name"] for p in profiles)
    fitting = max(1, min(len(profiles), int(budget) // LEAST))
    rest = [names[str(p["name"])] for p in profiles[fitting:]]
    more = f"{len(rest)} more columns"
    listed = name_some(rest, 0.1 * budget)
    end = [f"{more}: {listed}" if listed else f"{more}."] if rest else []
    begin = [text for text in begin if text]
    share = (budget - sum(count_tokens(text) + 2 for text in begin + end) - 2 * (fitting - 1)) // fitting
    return within("\n\n".join([*begin, *(_told(p, share, names[str(p["name"])]) for p in profiles[:fitting]), *end]), budget)


def digest_series(values: Sequence[Any], times: Sequence[Any] | None = None, *, name: str = "series",
                  budget: int = 500) -> str:
    """Profile a series and describe it in at most ``budget`` tokens, its name included."""
    return render_series(profile_series(values, times, name=name), budget)


def numeric_columns(columns: Columns, time_column: str | None = None) -> list[str]:
    return [name for name, values in columns.items() if name != time_column and numbers(values)[1] >= 0.95]


def digest_table_series(data: Any, time_column: str, value_columns: Sequence[str] | None = None,
                        budget: int = 800) -> str:
    """Describe several numeric columns of a table as time series over ``time_column``."""
    columns = load_table(data)
    for name in (time_column, *(value_columns or ())):
        if name not in columns:
            raise KeyError(f"no column {name!r}")
    times = columns[time_column]
    names = list(value_columns) if value_columns else numeric_columns(columns, time_column)
    return render_several([profile_series(columns[name], times, name=name) for name in names], budget, columns)
