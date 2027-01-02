"""Profiling a time series: level, trend, seasonality, lasting changes, anomalies, recent change, shape."""

from __future__ import annotations

import math
from bisect import bisect_left
from collections.abc import Mapping, Sequence
from datetime import datetime
from itertools import accumulate, pairwise
from typing import Any

from .changes import from_pieces, lasting_changes
from .load import (
    Columns,
    Table,
    datetimes,
    day_order,
    label,
    load_table,
    open_date,
    read_columns,
    spacing,
    timestamp,
    zone,
)
from .notation import Numbers, is_missing
from .stats import (
    best_period,
    counted,
    fmt,
    mad,
    mean,
    quantile,
    rdp,
    rolling_median,
    std,
    theil_sen,
    usual_distance,
)
from .tokens import (
    ESTIMATE,
    NAME_TOKENS,
    Tokens,
    call,
    fitted,
    most_tokens,
    name_some,
    outside,
    shorten,
)

LEAST = 200  # tokens in which one of several series is told
_PACES = (("year", 365.2425), ("day", 1.0), ("hour", 1 / 24), ("minute", 1 / 1440), ("second", 1 / 86400))  # in days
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


def _change(after: float, before: float, scale: float) -> float:
    """Relative change; not a number from a level that is zero apart from rounding."""
    return (after - before) / abs(before) if abs(before) > 1e-9 * scale else math.nan


def _level(values: Sequence[float]) -> float:
    """The mean, with values far from the median pulled in."""
    ordered = sorted(values)
    median = quantile(ordered, 0.5)
    reach = 4 * 1.4826 * mad(ordered)
    return mean([min(max(v, median - reach), median + reach) for v in values])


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


def _is_rhythm(xs: Sequence[float], ys: Sequence[float], adjusted: Sequence[float], period: int) -> bool:
    """Whether the values repeat, and did not just go up and down between a few levels, which looks alike from afar. A
    rhythm brings them closer to straight pieces than more pieces do, or it shows in what the pieces leave as well. Each
    further piece takes three figures: where it starts, its level and its slope."""
    def left(values: list[float], fitted: int) -> float:  # every figure taken from the values brings them closer by chance
        return mean([abs(v) for v in values]) / math.sqrt(max(1, len(values) - fitted))

    with_it, without = lasting_changes(xs, adjusted), lasting_changes(xs, ys)
    plain = from_pieces(xs, ys, without)
    return (left(from_pieces(xs, adjusted, with_it), 3 * len(with_it) + 2 + period) < left(plain, 3 * len(without) + 2)
            or best_period(plain, [period]) is not None)


def _anomalies(values: Sequence[float], near: int, size: float) -> list[tuple[int, float, int]]:
    """Points at least five robust standard deviations away from the median of the points around them, the
    farthest first. The window is a tenth of the series (13 to 10,000 points), because the median of a narrower
    one follows an unusual stretch. Points within ``near`` of each other are one event, told by its farthest
    point: its index, z-score and size. A point near an end has the window on one side only, so that it is
    measured by how far the others are from the window on that side of them. The turn of a smooth curve is no
    anomaly: what the values usually move from one point to the next is taken for usual too. ``size`` is how large
    the values were before the trend was taken out: what is tiny next to it is rounding."""
    n, half = len(values), max(6, min(len(values) // 20, 5000))
    middles = rolling_median(values, 2 * half + 1)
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
    values: Sequence[Any] | Numbers,
    times: Sequence[Any] | None = None,
    *,
    name: str = "",
    key_points: int = 12,
    sensitivity: str = "normal",
    decimal: str | None = None,
    day_first: bool | None = None,
) -> dict[str, Any]:
    """Machine-readable profile of one series. ``times`` are datetimes or date strings. ``sensitivity`` tells how
    plain a lasting change has to be to be told: "low", "normal" or "high". For texts that can be read either way,
    ``decimal`` is the mark before the decimals, "." or ",", and ``day_first`` the order in dates such as
    01/02/2026."""
    read = values if isinstance(values, Numbers) else read_columns({name: list(values)}, decimal)[name]
    parsed = read.finite
    ts: list[datetime] = []
    if times is None:
        ys = [v for v in parsed if v is not None]
    else:
        times = list(times)
        if len(times) != len(parsed):
            raise ValueError(f"{name or 'series'}: {len(parsed)} values but {len(times)} times")
        moments, readable = datetimes(times, day_first)
        written = next((t for t in times if not is_missing(t)), None)
        if not readable and written is not None:
            raise ValueError(f"the times hold no dates that can be read (the first is {str(written)[:40]!r})")
        pairs = sorted(((m, v) for m, v in zip(moments, parsed) if m is not None and v is not None),
                       key=lambda p: timestamp(p[0]))
        ts, ys = [m for m, _ in pairs], [v for _, v in pairs]
    n = len(ys)
    missing = len(parsed) - n
    out: dict[str, Any] = {"name": name, "points": n, "missing": missing, "unit": read.unit, "unclear": read.doubt,
                           "unclear_dates": None if times is None or day_first is not None else open_date(times)}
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
    period = out.get("season", {}).get("period")
    positions = steps.positions if steps and step else list(range(n))
    adjusted = _without_season(ys, positions, period) if period else ys
    if period and not _is_rhythm(xs, ys, adjusted, period):
        del out["season"]
        period, adjusted = None, ys
    lasting = lasting_changes(xs, adjusted, sensitivity)
    span = max(10, period or 0, n // 20)  # the points on each side that tell the levels before and after
    out["changes"] = []
    for a, change, b in zip([0, *(c.at for c in lasting)], lasting, [*(c.at for c in lasting[1:]), n]):
        at = change.at
        if change.kind == "level":
            before, after = _level(adjusted[max(a, at - span) : at]), _level(adjusted[at : min(b, at + span)])
        else:
            before, after = (theil_sen(xs[i:j], adjusted[i:j]) * (86400 if has_time else 1) for i, j in ((a, at), (at, b)))
        out["changes"].append({"at": _label(ts[at] if has_time else None, at), "index": at, "kind": change.kind,
                               "before": before, "after": after, "strength": change.strength})
    smooth: list[float] = ys
    if n >= 20:
        window = max(5, min((period or 12) + 1, 51))
        smooth = rolling_median(ys, window)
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


def pace_of(profile: Mapping[str, Any]) -> tuple[str, float]:
    """The unit in which slopes are told, and its length in days: the longest of which the series has at least three."""
    if profile.get("start") is None:
        return "point", 1.0
    days = (timestamp(profile["end"]) - timestamp(profile["start"])) / 86400
    return next(((unit, size) for unit, size in _PACES if days >= 3 * size), _PACES[-1])


def _series(name: str) -> str:
    return f"Series {name}" if name else "Series"


def _lines(profile: dict[str, Any], name: str, brevity: int = 0) -> list[str]:
    """The lines of the digest, the most important first. With more ``brevity`` the shape gets fewer points and
    then goes, fewer of the anomalies are listed, the recent change goes and the level loses its places."""
    n = profile["points"]
    head = f"{_series(name)}{f' ({unit})' if (unit := profile.get('unit')) else ''}: {counted(f'{n:,}', 'point')}"
    if profile.get("start") is not None:
        head += f", {_label(profile['start'], 0)} to {_label(profile['end'], n - 1)}{zone(profile['start'])}"
    from .table import _step_label, unclear

    if profile.get("step_seconds"):
        head += f", every {_step_label(profile['step_seconds'])}" + ("" if profile["regular"] else " (irregular)")
        if profile.get("gaps"):
            head += f", {counted(profile['gaps'], 'gap')} ({counted(profile['gap_points'], 'point')} missing)"
    if profile.get("repeated_times"):
        head += f", {counted(profile['repeated_times'], 'repeated time')}"
    if profile.get("missing"):
        head += f", {counted(profile['missing'], 'row')} without a number" + (" or a date" if profile["start"] is not None else "")
    for what in ("scale", "dates"):
        if doubt := profile.get("unclear" if what == "scale" else "unclear_dates"):
            head += f"; {what} unclear, {unclear(doubt)}"
    lines = [head + "."]
    if brevity < 6:
        lines.append(
            f"Level: mean {fmt(profile['mean'])}, median {fmt(profile['median'])}, std {fmt(profile['std'])}; "
            f"min {fmt(profile['min'])} at {profile['min_at']}; max {fmt(profile['max'])} at {profile['max_at']}; "
            f"first {fmt(profile['first'])}, last {fmt(profile['last'])}."
        )
    else:
        lines.append(f"Level: mean {fmt(profile['mean'])}, min {fmt(profile['min'])}, max {fmt(profile['max'])}.")
    pace, days = pace_of(profile)
    trend = profile.get("trend")
    if trend:
        rate = (trend["per_step"] if trend["per_day"] is None else trend["per_day"]) * days
        change = "" if math.isnan(trend["change"]) else f", last tenth vs first tenth {trend['change']:+.1%}"
        lines.append(f"Trend: {trend['direction']} (robust slope {fmt(rate)} per {pace}{change}).")
    if profile.get("season"):
        season = profile["season"]
        step = profile.get("step_seconds") if profile.get("regular") and not profile["repeated_times"] else None
        lines.append(f"Seasonality: repeats {_period_text(season, step)}, "
                     f"autocorrelation {season['strength']:.2f}.")
    changes = profile.get("changes", [])
    plainest = sorted(changes, key=lambda c: -c["strength"])[: 8 if brevity < 2 else 5 if brevity < 4 else 3 if brevity < 6 else 1]
    for kind, title, size in (("level", "Level shifts", 1.0), ("trend", f"Trend changes (per {pace})", days)):
        told = [c for c in changes if c["kind"] == kind and c in plainest]
        more = sum(c["kind"] == kind for c in changes) - len(told)
        if told:
            text = "; ".join(f"at {c['at']} {fmt(c['before'] * size)} -> {fmt(c['after'] * size)}" for c in told)
            lines.append(f"{title}: {text}" + (f"; {more} more" if more else "") + ".")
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
        size = f": {counted(format(profile['points'], ','), 'point')}."
        for brevity in range(7):
            text = "\n".join(_lines(profile, name, brevity))
            if most_tokens(text) <= budget:
                return text
        while "\n" in text:
            text = text.rpartition("\n")[0]
            if most_tokens(text) <= budget:
                return text
    return _series(shorten(name, budget - most_tokens("Series" + size))) + size


def render_series(profile: dict[str, Any], budget: int = 500, *, tokens: Tokens = ESTIMATE) -> str:
    """Text digest in at most ``budget`` tokens, the name included: as much detail as they can hold. ``tokens`` says how
    to count them: see :func:`token_counter`. When not even the shortest text fits, it is returned with a
    ``BudgetWarning``."""
    return fitted(lambda room: _told(profile, room, profile["name"]), budget, tokens)


def render_several(profiles: Sequence[dict[str, Any]], budget: int = 800, columns: Columns | None = None, *,
                   tokens: Tokens = ESTIMATE) -> str:
    """Several series in one budget. Those that it has no room for are named. ``columns`` is the table that they
    come from: what it says next to its rows is told first."""
    return fitted(lambda room: _all_told(profiles, room, columns), budget, tokens)


def _all_told(profiles: Sequence[dict[str, Any]], budget: float, columns: Columns | None) -> str:
    if not profiles:
        return "No numeric columns to describe."
    begin = ["\n".join(outside(columns.beside, columns.comment, 0.12 * budget))] if isinstance(columns, Table) else []
    names = call(p["name"] for p in profiles)
    fitting = max(1, min(len(profiles), int(budget) // LEAST))
    rest = [names[str(p["name"])] for p in profiles[fitting:]]
    more = f"{len(rest)} more columns"
    listed = name_some(rest, 0.1 * budget)
    end = [f"{more}: {listed}" if listed else f"{more}."] if rest else []
    begin = [text for text in begin if text]
    share = (budget - sum(most_tokens(text) + 2 for text in begin + end) - 2 * (fitting - 1)) // fitting
    return "\n\n".join([*begin, *(_told(p, share, names[str(p["name"])]) for p in profiles[:fitting]), *end])


def digest_series(values: Sequence[Any], times: Sequence[Any] | None = None, *, name: str = "",
                  budget: int = 500, tokens: Tokens = ESTIMATE, sensitivity: str = "normal", decimal: str | None = None,
                  day_first: bool | None = None) -> str:
    """Profile a series and describe it in at most ``budget`` tokens, its name included. ``sensitivity`` tells how
    plain a lasting change has to be to be told: "low", "normal" or "high". ``tokens``, ``decimal`` and ``day_first``
    are those of :func:`digest_table`."""
    profile = profile_series(values, times, name=name, sensitivity=sensitivity, decimal=decimal, day_first=day_first)
    return render_series(profile, budget, tokens=tokens)


def numeric_columns(numbers: Mapping[str, Numbers], time_column: str | None = None) -> list[str]:
    return [name for name, read in numbers.items() if name != time_column and read.share >= 0.95]


def digest_table_series(data: Any, time_column: str, value_columns: Sequence[str] | None = None,
                        budget: int = 800, *, tokens: Tokens = ESTIMATE, sensitivity: str = "normal",
                        decimal: str | None = None, day_first: bool | None = None) -> str:
    """Describe several numeric columns of a table as time series over ``time_column``. The options are those of
    :func:`digest_series`."""
    columns = load_table(data)
    for name in (time_column, *(value_columns or ())):
        if name not in columns:
            raise KeyError(f"no column {name!r}")
    times, numbers, order = columns[time_column], read_columns(columns, decimal), day_order(columns) if day_first is None else day_first
    names = list(value_columns) if value_columns else numeric_columns(numbers, time_column)
    profiles = [profile_series(numbers[name], times, name=name, sensitivity=sensitivity, day_first=order) for name in names]
    return render_several(profiles, budget, columns, tokens=tokens)
