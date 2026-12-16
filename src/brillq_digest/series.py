"""Profiling a time series: level, trend, seasonality, shifts, anomalies, recent change, shape."""

from __future__ import annotations

import itertools
import math
from collections import Counter
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

from .load import datetimes, is_missing, load_table, numbers, timestamp
from .stats import best_period, fmt, level_shifts, mad, mean, quantile, rdp, std, theil_sen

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
    if moment is None:
        return f"#{index}"
    if moment.hour or moment.minute or moment.second:
        return moment.strftime("%Y-%m-%d %H:%M")
    return moment.strftime("%Y-%m-%d")


def _rolling_median(values: Sequence[float], window: int) -> list[float]:
    half = window // 2
    out = []
    for i in range(len(values)):
        segment = sorted(values[max(0, i - half) : i + half + 1])
        out.append(quantile(segment, 0.5))
    return out


def profile_series(
    values: Sequence[Any],
    times: Sequence[Any] | None = None,
    *,
    name: str = "series",
    key_points: int = 12,
) -> dict[str, Any]:
    """Machine-readable profile of one series. ``times`` are datetimes or date strings."""
    parsed, _ = numbers(list(values))
    moments: list[datetime | None] = list(datetimes(list(times))[0]) if times is not None else [None] * len(parsed)
    pairs = [(m, v) for m, v in zip(moments, parsed) if v is not None]
    if times is not None:
        pairs = [(m, v) for m, v in pairs if m is not None]
        pairs.sort(key=lambda p: timestamp(p[0]))  # type: ignore[arg-type]
    missing = len(parsed) - len(pairs)
    ys = [v for _, v in pairs]
    ts = [m for m, _ in pairs]
    n = len(ys)
    out: dict[str, Any] = {"name": name, "points": n, "missing": missing}
    if n == 0:
        return out
    has_time = times is not None and n > 0
    xs = [timestamp(m) for m in ts] if has_time else [float(i) for i in range(n)]  # type: ignore[arg-type]
    ordered = sorted(ys)
    imax = max(range(n), key=lambda i: ys[i])
    imin = min(range(n), key=lambda i: ys[i])
    out.update({
        "start": ts[0] if has_time else None, "end": ts[-1] if has_time else None,
        "first": ys[0], "last": ys[-1], "mean": mean(ys), "median": quantile(ordered, 0.5), "std": std(ys),
        "min": ys[imin], "min_at": _label(ts[imin] if has_time else None, imin),
        "max": ys[imax], "max_at": _label(ts[imax] if has_time else None, imax),
    })
    step = None
    if has_time and n > 2:
        diffs = Counter(round(b - a, 3) for a, b in itertools.pairwise(xs) if b > a)
        if diffs:
            step = diffs.most_common(1)[0][0]
            gaps = [(a, b) for a, b in itertools.pairwise(xs) if b - a > 1.5 * step]
            out["step_seconds"] = step
            out["gaps"] = len(gaps)
            out["gap_points"] = int(sum(round((b - a) / step) - 1 for a, b in gaps))
    if n >= 3:
        per_step = theil_sen(list(range(n)), ys) if not has_time else theil_sen(xs, ys)
        tenth = max(1, n // 10)
        head, tail = mean(ys[:tenth]), mean(ys[-tenth:])
        change = (tail - head) / abs(head) if head else math.nan
        spread = out["std"] or 1.0
        total_move = per_step * ((xs[-1] - xs[0]) if has_time else (n - 1))
        direction = "flat"
        if abs(total_move) > 0.5 * spread:
            direction = "rising" if total_move > 0 else "falling"
        out["trend"] = {
            "direction": direction,
            "per_day": per_step * 86400 if has_time else None,
            "per_step": per_step if not has_time else None,
            "head_mean": head, "tail_mean": tail, "change": change,
        }
    if n >= 16:
        candidates = None
        names: dict[int, str] = {}
        if step is not None:
            options = min(_SEASONS.items(), key=lambda kv: abs(math.log(kv[0] / step)))
            if abs(math.log(options[0] / step)) < 0.2:
                candidates = [p for p, _ in options[1] if p * 2 < n]
                names = dict(options[1])
        if candidates is None and n <= 3000:
            candidates = list(range(2, min(n // 3, 400) + 1))
        if candidates:
            found = best_period(ys, candidates)
            if found:
                out["season"] = {"period": found[0], "strength": found[1], "name": names.get(found[0])}
    if n >= 20:
        period = out.get("season", {}).get("period")
        adjusted = list(ys)
        if period:
            positions = [round((x - xs[0]) / step) for x in xs] if step else list(range(n))
            phases: dict[int, list[float]] = {}
            for pos, y in zip(positions, ys):
                phases.setdefault(pos % period, []).append(y)
            profile_by_phase = {k: quantile(sorted(v), 0.5) for k, v in phases.items()}
            level = quantile(ordered, 0.5)
            adjusted = [y - profile_by_phase[pos % period] + level for pos, y in zip(positions, ys)]
        adj_sorted = sorted(adjusted)
        center0 = quantile(adj_sorted, 0.5)
        scale0 = 1.4826 * mad(adj_sorted) or 1.0
        clipped = [min(max(v, center0 - 4 * scale0), center0 + 4 * scale0) for v in adjusted]
        width = max(10, period or 0)
        work, factor = clipped, 1
        if n > 4000:
            factor = math.ceil(n / 2000)
            work = [mean(clipped[i : i + factor]) for i in range(0, n, factor)]
            width = max(5, width // factor)
        shifts = []
        for cut in level_shifts(work, width):
            idx = min(n - 1, cut * factor)
            span = width * factor
            before = mean(clipped[max(0, idx - span) : idx])
            after = mean(clipped[idx : idx + span])
            shifts.append({"at": _label(ts[idx] if has_time else None, idx), "before": before, "after": after})
        out["shifts"] = shifts
        window = (out.get("season", {}).get("period") or 12) + 1
        window = max(5, min(window, 51))
        baseline = _rolling_median(ys, window) if n <= 20000 else [quantile(ordered, 0.5)] * n
        if n <= 20000:
            out["_baseline"] = baseline
        residuals = [y - b for y, b in zip(ys, baseline)]
        res_sorted = sorted(residuals)
        center = quantile(res_sorted, 0.5)
        spread = 1.4826 * mad(res_sorted)
        anomalies = []
        if spread > 0:
            for i, r in enumerate(residuals):
                z = (r - center) / spread
                if abs(z) >= 5:
                    anomalies.append({"at": _label(ts[i] if has_time else None, i), "value": ys[i], "z": z})
        anomalies.sort(key=lambda a: -abs(a["z"]))
        out["anomalies"] = anomalies[:6]
        out["anomaly_count"] = len(anomalies)
        recent = max(5, n // 10)
        if out.get("season"):
            recent = max(recent, out["season"]["period"])
        if 2 * recent <= n:
            now, before = mean(ys[-recent:]), mean(ys[-2 * recent : -recent])
            out["recent"] = {"points": recent, "mean": now, "before": before,
                             "change": (now - before) / abs(before) if before else math.nan}
    if n >= 3:
        smooth = out.pop("_baseline", None) or ys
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


def render_series(profile: dict[str, Any], budget: int = 400) -> str:
    limit = budget * 4
    name = profile["name"]
    n = profile["points"]
    if n == 0:
        return f"Series {name}: no numeric values."
    head = f"Series {name}: {n:,} points"
    if profile.get("start") is not None:
        head += f", {_label(profile['start'], 0)} to {_label(profile['end'], n - 1)}"
    if profile.get("step_seconds"):
        from .table import _step_label

        head += f", every {_step_label(profile['step_seconds'])}"
        if profile.get("gaps"):
            head += f", {profile['gaps']} gaps ({profile['gap_points']} points missing)"
    if profile.get("missing"):
        head += f", {profile['missing']} empty values"
    lines = [head + "."]
    lines.append(
        f"Level: mean {fmt(profile['mean'])}, median {fmt(profile['median'])}, std {fmt(profile['std'])}; "
        f"min {fmt(profile['min'])} at {profile['min_at']}; max {fmt(profile['max'])} at {profile['max_at']}; "
        f"first {fmt(profile['first'])}, last {fmt(profile['last'])}."
    )
    trend = profile.get("trend")
    if trend:
        rate = (f"{fmt(trend['per_day'])} per day" if trend["per_day"] is not None
                else f"{fmt(trend['per_step'])} per point")
        change = "" if math.isnan(trend["change"]) else f", last tenth vs first tenth {trend['change']:+.1%}"
        lines.append(f"Trend: {trend['direction']} (robust slope {rate}{change}).")
    if profile.get("season"):
        season = profile["season"]
        lines.append(f"Seasonality: repeats {_period_text(season, profile.get('step_seconds'))}, "
                     f"autocorrelation {season['strength']:.2f}.")
    if profile.get("shifts"):
        text = "; ".join(f"at {s['at']} {fmt(s['before'])} -> {fmt(s['after'])}" for s in profile["shifts"])
        lines.append(f"Level shifts: {text}.")
    if profile.get("anomalies"):
        text = "; ".join(f"{a['at']} {fmt(a['value'])} (z {a['z']:+.1f})" for a in profile["anomalies"])
        more = profile["anomaly_count"] - len(profile["anomalies"])
        lines.append(f"Anomalies: {text}" + (f"; {more} more" if more > 0 else "") + ".")
    elif "anomalies" in profile:
        lines.append("Anomalies: none (robust z-score 5 or more).")
    if profile.get("recent"):
        r = profile["recent"]
        change = "" if math.isnan(r["change"]) else f" ({r['change']:+.1%})"
        lines.append(f"Recent: last {r['points']} points mean {fmt(r['mean'])} vs {fmt(r['before'])} before{change}.")
    shape = profile.get("shape")
    out: list[str] = []
    used = 0
    for line in lines:
        if used + len(line) + 1 > limit:
            break
        out.append(line)
        used += len(line) + 1
    if shape and used < limit:
        points = [f"{label} {fmt(value)}" for label, value in shape]
        label = "Shape of the rolling median" if profile.get("shape_smoothed") else "Shape"
        line = f"{label} ({len(points)} key points): " + ", ".join(points) + "."
        while len(points) > 4 and used + len(line) + 1 > limit:
            points = points[::2] if len(points) > 6 else points[:-1]
            line = f"{label} ({len(points)} key points): " + ", ".join(points) + "."
        if used + len(line) + 1 <= limit:
            out.append(line)
    return "\n".join(out)


def digest_series(values: Sequence[Any], times: Sequence[Any] | None = None, *, name: str = "series",
                  budget: int = 400) -> str:
    """Profile a series and describe it in about ``budget`` tokens."""
    return render_series(profile_series(values, times, name=name), budget)


def digest_table_series(data: Any, time_column: str, value_columns: Sequence[str] | None = None,
                        budget: int = 800) -> str:
    """Describe several numeric columns of a table as time series over ``time_column``."""
    columns = load_table(data)
    if time_column not in columns:
        raise KeyError(f"no column {time_column!r}")
    times = columns[time_column]
    names = list(value_columns) if value_columns else [
        name for name, values in columns.items()
        if name != time_column and numbers(values)[1] >= 0.95 and any(not is_missing(v) for v in values)
    ]
    if not names:
        return "No numeric columns to describe."
    share = max(150, budget // len(names))
    return "\n\n".join(digest_series(columns[name], times, name=name, budget=share) for name in names)


def utc(timestamp_value: float) -> datetime:
    return datetime.fromtimestamp(timestamp_value, tz=timezone.utc)
