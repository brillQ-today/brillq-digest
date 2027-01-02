"""Profiling a time series: level, trend, seasonality, lasting changes, anomalies, recent change, shape."""

from __future__ import annotations

import math
from bisect import bisect_left, insort
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from datetime import datetime
from itertools import pairwise
from typing import Any

from .changes import FEWEST, Change, from_pieces, lasting_changes, least_jump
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
    digits_for,
    fmt,
    mad,
    mean,
    pulled_in,
    quantile,
    rdp,
    rolling_median,
    running_sums,
    spread_of,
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


def _slope(xs: Sequence[float], ys: Sequence[float], size: float) -> float:
    """The robust slope, and 0 when it moves values of this ``size`` by no more than rounding does."""
    slope = theil_sen(xs, ys)
    return slope if abs(slope) * (xs[-1] - xs[0]) > 1e-9 * size else 0.0


def _cycle_means(values: Sequence[float], positions: Sequence[int], period: int, places: Sequence[int]) -> list[float]:
    """The mean of one whole cycle around each place, near the ends of the first or the last whole one."""
    sums, lost = running_sums(values)
    out: list[float] = []
    for place in places:
        start = max(positions[0], min(place - period // 2, positions[-1] + 1 - period))
        a, b = bisect_left(positions, start), bisect_left(positions, start + period)
        out.append((sums[b] - sums[a] + lost[b] - lost[a]) / (b - a) if b > a else out[-1])
    return out


def _by_phase(values: Iterable[float], positions: Sequence[int], period: int) -> dict[int, list[float]]:
    """The values at each place in the cycle."""
    phases: dict[int, list[float]] = {}
    for position, value in zip(positions, values):
        phases.setdefault(position % period, []).append(value)
    return phases


def _without_season(values: Sequence[float], positions: Sequence[int], period: int) -> list[float]:
    """The values without what is usual at their place in the cycle: the median over all cycles of the distance
    from the mean of one whole cycle around the point, which neither a trend nor a change of level distorts."""
    apart = [value - around for value, around in zip(values, _cycle_means(values, positions, period, positions))]
    usual = {phase: quantile(sorted(some), 0.5) for phase, some in _by_phase(apart, positions, period).items()}
    middle = mean(list(usual.values()))
    return [value - usual[position % period] + middle for position, value in zip(positions, values)]


def _is_rhythm(xs: Sequence[float], ys: Sequence[float], adjusted: Sequence[float], positions: Sequence[int], period: int) -> bool:
    """Whether the values repeat, and did not just go up and down between a few levels, which looks alike from afar. A
    rhythm brings them closer to straight pieces than more pieces do, or it shows in what the pieces leave as well. Each
    further piece takes three figures: where it starts, its level and its slope."""
    def left(values: list[float], fitted: int) -> float:  # every figure taken from the values brings them closer by chance
        return mean([abs(v) for v in values]) / math.sqrt(max(1, len(values) - fitted))

    with_it, without = lasting_changes(xs, adjusted), lasting_changes(xs, ys)
    plain = from_pieces(xs, ys, without)
    return (left(from_pieces(xs, adjusted, with_it), 3 * len(with_it) + 2 + period) < left(plain, 3 * len(without) + 2)
            or best_period(plain, [period], positions=positions) is not None)


def _levels_of_days(values: Sequence[float], positions: Sequence[int], period: int, days: Iterable[Sequence[int]],
                    rest: float, size: float) -> list[tuple[int, float]]:
    """The first point of each day and the level that it had, when most hours stay at ``rest``: what the day brought, by
    what its hours usually bring. Hours that bring nothing say nothing about the level, and neither does a day of them."""
    shares: dict[int, list[float]] = {}
    for position, value, around in zip(positions, values, _cycle_means(values, positions, period, positions)):
        if abs(around - rest) > 1e-9 * size:
            shares.setdefault(position % period, []).append((value - rest) / (around - rest))
    usual = {phase: quantile(sorted(some), 0.5) for phase, some in shares.items()}
    whole = mean(list(usual.values()))
    out = []
    for day in days:
        due = math.fsum(usual.get(positions[i] % period, 0.0) for i in day)
        if due > 0.1 * whole * len(day) > 0:
            out.append((day[0], rest + whole * math.fsum(values[i] - rest for i in day) / due))
    return out


def _means_of_days(adjusted: Sequence[float], week: int, days: Mapping[int, Sequence[int]], odd: Collection[int]) -> list[tuple[int, float]]:
    """The first point of each day and its mean, without anomalies and without what is usual on this day of the week of
    ``week`` days."""
    means = [mean([adjusted[i] for i in some if i not in odd] or [adjusted[i] for i in some]) for some in days.values()]
    if week > 1:
        means = _without_season(means, list(days), week)
    return [(some[0], level) for some, level in zip(days.values(), means)]


def _habits(values: Sequence[float], positions: Sequence[int], period: int, day: int, size: float, rest: float | None = None) -> dict[int, float]:
    """Points that lie far from what is usual at their hour, and as far on five of the seven days before or after: what
    is done there every day, but only for a part of the time, as when a car is charged at night from one day on. With the
    distance from the usual. Where the series is mostly at ``rest``, a point that rests at an hour that usually rests is
    none: nothing is done on a solar roof at night, however bright the day was."""
    phases: dict[int, list[int]] = {}
    days: dict[int, list[int]] = {}
    for i, position in enumerate(positions):
        phases.setdefault(position % period, []).append(i)
        days.setdefault((position - positions[0]) // day, []).append(i)
    off = [value - around for value, around in zip(values, _cycle_means(values, positions, period, positions))]
    wide = 0.5 * 1.4826 * mad(sorted(off))
    limits = [0.0] * len(off)
    for same in phases.values():
        # What began in the middle of the series must not leave the usual between before and after. So the last tenth does
        # not count, and of two values in the middle, the one that is there first does.
        first = [off[i] for i in same[: max(1, int(0.9 * len(same)))]]
        middle = sorted(first)[(len(first) - 1) // 2 : len(first) // 2 + 1]
        usual = next(v for v in first if min(abs(v - middle[0]), abs(v - middle[-1])) <= 1e-9 * size)
        moves = sorted(abs(off[b] - off[a]) for a, b in pairwise(same)) or [0.0]  # one change does not widen these
        for i in same:
            off[i] -= usual
            limits[i] = max(5 * 1.4826 / math.sqrt(2) * quantile(moves, 0.5), wide, 1e-9 * size)
    for some in days.values():  # where a few hours bring much, the others seem low
        most = sorted(off[i] for i in some)[(len(some) - 1) // 2]
        for i in some:
            off[i] -= most
    asleep = {phase for phase, same in phases.items() if 2 * sum(values[i] == rest for i in same) > len(same)}
    far = {positions[i]: (i, off[i]) for i, limit in enumerate(limits)
           if abs(off[i]) > limit and not (values[i] == rest and positions[i] % period in asleep)}

    def often(place: int, off: float) -> bool:
        return any(sum(far.get(place + k * day, (0, 0.0))[1] * off > 0 for k in way) >= 5 for way in (range(1, 8), range(-7, 0)))

    return {i: off for place, (i, off) in far.items() if often(place, off)}


def _sides(lasting: Sequence[Change], k: int, end: int, span: int) -> tuple[range, range]:
    """The places before and after a change: no more than ``span`` on each side, and only up to the next change."""
    at = lasting[k].at
    first, last = lasting[k - 1].at if k else 0, lasting[k + 1].at if k + 1 < len(lasting) else end
    return range(max(first, at - span), at), range(at, min(last, at + span))


def _figures(lasting: Sequence[Change], xs: Sequence[float], ys: Sequence[float], span: int, size: float, slight: float,
             digits: int) -> list[tuple[Change, float, float]]:
    """The changes with the level before and after each, or the slope. Where many values are the same, the robust slopes can
    be alike on both sides; then the levels have to show the change. One that they do not show is none, and neither is one
    that is ``slight``, less than a tenth of how far the values lie around the levels, or too small for the ``digits`` with
    which these are written."""
    told = []
    for k, change in enumerate(lasting):
        least = max(change.least, slight)
        if change.kind == "trend":
            sides = _sides(lasting, k, len(ys), len(ys))
            old, new = (_slope([xs[j] for j in side], [ys[j] for j in side], size) for side in sides)
            if abs(new - old) * min(xs[side[-1]] - xs[side[0]] for side in sides) < least:
                change = change._replace(kind="level")
        if change.kind == "level":
            near = [pulled_in([ys[j] for j in side]) for side in _sides(lasting, k, len(ys), span)]
            old, new = map(mean, near)
            around = math.sqrt(mean([(y - level) ** 2 for some, level in zip(near, (old, new)) for y in some]))
            if abs(new - old) < max(least, 0.1 * around) or fmt(old, digits) == fmt(new, digits):
                return _figures([*lasting[:k], *lasting[k + 1 :]], xs, ys, span, size, slight, digits)
        told.append((change, old, new))
    return told


def _one_sided(brought: Sequence[float], changes: Sequence[Change], span: int) -> list[Change]:
    """The changes of level that tell where habits come from: these bring the days on one side much more than those on
    the other. ``brought`` is what they bring to the mean of each day."""
    some = mean([abs(amount) for amount in brought if amount] or [0.0])
    told = []
    for k, change in enumerate(changes):
        before, after = (mean([brought[j] for j in side]) for side in _sides(changes, k, len(brought), span))
        if change.kind == "level" and some and abs(after - before) >= 0.5 * some:
            told.append(change)
    return told


def _begun(xs: Sequence[float], levels: Sequence[float], without: Sequence[float], brought: Sequence[float], sensitivity: str,
           span: int) -> list[Change]:
    """The lasting changes of the ``levels`` of whole days: where habits begin or end, and those of the days ``without``
    the habits."""
    least = least_jump(levels, sensitivity)
    begun = [change._replace(least=least) for change in _one_sided(brought, lasting_changes(xs, brought, sensitivity, span, jumps=True), span)]
    others = [change._replace(least=max(change.least, least)) for change in lasting_changes(xs, without, sensitivity, span)
              if all(abs(change.at - one.at) >= max(4, len(brought) // 25) for one in begun)]
    return sorted(begun + others)


def _with_habits(
    xs: Sequence[float], ys: Sequence[float], positions: Sequence[int], cycles: tuple[int, int, int], days: Mapping[int, Sequence[int]],
    habits: Mapping[int, float], unusual: Callable[[Sequence[float], Collection[int]], list[tuple[int, float, list[int]]]],
    sensitivity: str, size: float, slight: float, digits: int,
) -> tuple[list[float], list[tuple[int, float, list[int]]], list[tuple[int, float]], list[tuple[Change, float, float]]] | None:
    """Whole days, compared with what habits bring to them: the values without the rhythm, the anomalies, the first point
    and the level of each day, and their lasting changes. Nothing when none of these changes tells where the habits come
    from. ``cycles`` are the lengths of the rhythm, of a day and of a week."""
    period, day, week = cycles
    calm = [y - habits.get(i, 0.0) for i, y in enumerate(ys)]  # the rhythm is that of the values without them
    steady = _without_season(calm, positions, period)
    strange = unusual(steady, habits)
    odd = {i for _, _, event in strange for i in event}
    by_hour = steady if period == day else _without_season(calm, positions, day)
    without = _means_of_days(by_hour, week // day, days, odd)
    levels = _means_of_days([y + habits.get(i, 0.0) for i, y in enumerate(by_hour)], week // day, days, odd)
    brought = [mean([habits.get(i, 0.0) for i in some]) for some in days.values()]
    places, heights, span = [xs[i] for i, _ in levels], [level for _, level in levels], max(10, len(levels) // 20)
    figures = _figures(_begun(places, heights, [level for _, level in without], brought, sensitivity, span), places, heights, span, size, slight, digits)
    if not _one_sided(brought, [change for change, _, _ in figures], span):
        return None
    return [y + habits.get(i, 0.0) for i, y in enumerate(steady)], strange, levels, figures


def _hours(values: Sequence[float], positions: Sequence[int], day: int, sides: Iterable[Iterable[Sequence[int]]],
           odd: Collection[int], size: float) -> tuple[int, int] | None:
    """A point at the first and one at the last of the hours from which most of a change comes: the one that changed most,
    and those next to it that changed at least half as much. ``sides`` are the days before and after the change. Nothing
    when these hours are more than half of the day, or when most of the change comes from others. What is tiny next to the
    ``size`` of the values is rounding."""
    means: list[dict[int, float]] = []
    point: dict[int, int] = {}
    for days in sides:
        hours: dict[int, list[float]] = {}
        for i in (i for some in days for i in some if i not in odd):
            hours.setdefault(positions[i] % day, []).append(values[i])
            point[positions[i] % day] = i
        means.append({hour: mean(some) for hour, some in hours.items()})
    moved = {hour: means[1][hour] - level for hour, level in means[0].items() if hour in means[1]}
    moved = {hour: move if abs(move) > 1e-9 * size else 0.0 for hour, move in moved.items()}
    most = max(moved.values(), key=abs, default=0.0)
    if not most:
        return None
    first = last = next(hour for hour, move in moved.items() if move == most)
    while last - first < day and 2 * moved.get((first - 1) % day, 0.0) / most >= 1:
        first -= 1
    while last - first < day and 2 * moved.get((last + 1) % day, 0.0) / most >= 1:
        last += 1
    if 2 * (last - first + 1) > day or 2 * sum(abs(moved[hour % day]) for hour in range(first, last + 1)) < math.fsum(map(abs, moved.values())):
        return None
    return point[first % day], point[last % day]


def _course(adjusted: Sequence[float], positions: Sequence[int], window: int, strange: Iterable[Sequence[int]]) -> list[float]:
    """The mean of ``window`` places around each point: whole cycles, in which the rhythm does not show. Anomalies shorter
    than half of it are left out."""
    left_out = {i for event in strange if 2 * len(event) < window for i in event}
    usual = [i for i in range(len(adjusted)) if i not in left_out]
    return _cycle_means([adjusted[i] for i in usual], [positions[i] for i in usual], window, positions)


def _unchanging(values: Sequence[float]) -> list[range]:
    """Where one value stands still far longer than it usually does, as when a meter fails: at least six points, three
    times as many as the longest of the usual stretches, and more than chance could bring. At most six such places. The
    other points tell what is usual: when they are few, they have to move, and not to be the odd ones in a list of prices."""
    starts = [0, *(i for i in range(1, len(values)) if values[i] != values[i - 1]), len(values)]
    runs = sorted((range(a, b) for a, b in pairwise(starts)), key=len, reverse=True)
    for count in range(min(6, len(runs) - 1), 0, -1):
        usual, rest = len(runs[count]), sum(map(len, runs[count:]))
        alike = (rest - len(runs) + count + 1) / (rest + 2)  # how often a value is followed by the same one
        shortest = len(runs[count - 1])
        known = rest >= FEWEST and (2 * rest >= len(values) or alike <= 0.5)
        if known and shortest >= max(6, 3 * usual) and len(values) * alike ** (shortest - 1) < 0.01:
            return sorted(runs[:count], key=lambda run: run.start)
    return []


def _usual_slope(xs: Sequence[float], ys: Sequence[float]) -> float:
    """How steep the series is in most places: the median of the slopes between points a fiftieth of the series apart.
    Values that rise in steps, such as prices, are level in most places, although the series as a whole rises."""
    apart = max(2, len(ys) // 50)
    slopes = sorted((d - b) / (c - a) for a, b, c, d in zip(xs, ys, xs[apart:], ys[apart:]) if c > a)
    return quantile(slopes, 0.5) if slopes else 0.0


def _medians_at_the_end(values: Sequence[float], half: int) -> list[float]:
    """For each of the first ``half`` points, the median of all points at most ``half`` places away."""
    around, medians = sorted(values[:half]), []
    for value in values[half:2 * half]:
        insort(around, value)
        medians.append(quantile(around, 0.5))
    return medians


def _anomalies(values: Sequence[float], near: int, size: float, usual: Collection[int]) -> list[tuple[int, float, list[int]]]:
    """Points at least five robust standard deviations away from the median of the points around them, the
    farthest first. The window is a tenth of the series (13 to 10,000 points), because the median of a narrower
    one follows an unusual stretch. Points within ``near`` of each other are one event, told by its farthest
    point: its index, its z-score and all points of the event. A point near an end has the window on one side only, so that it is
    measured by how far the others are from the window on that side of them. It also has to stand out from the points right
    around it: a level of its own at an end, longer than half the window, is none. The turn of a smooth curve is no
    anomaly: what the values usually move from one point to the next is taken for usual too. ``size`` is how large
    the values were before the trend was taken out: what is tiny next to it is rounding. The points in ``usual`` are
    known to be usual at their hour."""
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
        if ahead:
            around = _medians_at_the_end(values if ahead > 0 else values[::-1], half)
            for i, median in zip(judged, around if ahead > 0 else reversed(around)):
                apart[i] = min(apart[i], values[i] - median, key=abs)
        for i in judged:
            scores[i] = apart[i] / spread if spread > rounding and i not in usual else 0.0
    events: list[list[int]] = []
    for i, z in enumerate(scores):
        if abs(z) >= 5:
            if events and i - events[-1][-1] <= near:
                events[-1].append(i)
            else:
                events.append([i])
    strongest = [(max(event, key=lambda i: abs(scores[i])), event) for event in events]
    return sorted(((i, scores[i], event) for i, event in strongest), key=lambda e: -abs(e[1]))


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
    rows: list[int] = []
    if times is None:
        rows = [i for i, v in enumerate(parsed) if v is not None]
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
    labels = [_label(m, i) for i, m in enumerate(ts)] if has_time else [_label(None, i) for i in rows]
    xs = [timestamp(m) for m in ts] if has_time else list(map(float, rows))
    ordered = sorted(ys)
    imax = max(range(n), key=lambda i: ys[i])
    imin = min(range(n), key=lambda i: ys[i])
    out.update({
        "start": ts[0] if has_time else None, "end": ts[-1] if has_time else None,
        "first": ys[0], "last": ys[-1], "mean": mean(ys), "median": quantile(ordered, 0.5), "std": std(ys),
        "min": ys[imin], "min_at": labels[imin], "max": ys[imax], "max_at": labels[imax], "digits": digits_for(ordered),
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
        per_step = _slope(xs, ys, size)
        spread = out["std"] or 1.0
        total_move = per_step * (xs[-1] - xs[0])
        direction = "flat"
        if abs(total_move) > 0.5 * spread:
            direction = "rising" if total_move > 0 else "falling"
        out["trend"] = {
            "direction": direction,
            "per_day": per_step * 86400 if has_time else None,
            "per_step": per_step if not has_time else None,
        }
    positions = steps.positions if steps and step else list(range(n)) if has_time else rows
    if n >= 16:
        candidates: list[int] | None = None
        names: dict[int, str] = {}
        if step is not None:
            options = min(_SEASONS.items(), key=lambda kv: abs(math.log(kv[0] / step)))
            if abs(math.log(options[0] / step)) < 0.2:
                candidates = [p for p, _ in options[1] if p * 2 < n]
                names = dict(options[1])
        if candidates is None:  # looked for in the latest points of a long series, then checked on all
            recent_ys = ys[-3000:]
            likely = best_period(recent_ys, range(2, min(len(recent_ys) // 3, 400) + 1), positions=positions[-3000:])
            candidates = [likely[0]] if likely else []
        if candidates:
            found = best_period(ys, candidates, positions=positions, known=bool(names))
            if found:
                out["season"] = {"period": found[0], "strength": found[1], "name": names.get(found[0])}
    still = _unchanging(ys) if n >= 20 else []
    out["unchanging"] = [{"value": ys[run.start], "from": labels[run.start], "to": labels[run.stop - 1], "points": len(run)} for run in still]
    # a stretch like this in the middle tells nothing about what changed; one at an end may be the change itself
    resting = {i for run in still if run.start > 0 and run.stop < n for i in run}
    moving = [i for i in range(n) if i not in resting]

    def picked(some: Sequence[Any]) -> Sequence[Any]:
        return [some[i] for i in moving] if resting else some

    period = out.get("season", {}).get("period")
    adjusted = _without_season(ys, positions, period) if period else ys
    if period and not _is_rhythm(picked(xs), picked(ys), picked(adjusted), picked(positions), period):
        del out["season"]
        period, adjusted = None, ys
    near = max(5, min((period or 12) + 1, 51)) // 2
    # what is usual at this hour or in this month is no anomaly, and neither is the trend; three rounds are needed to
    # know the usual
    three_rounds = period and positions[-1] - positions[0] >= 3 * period - 1

    def unusual(heights: Sequence[float], usual: Collection[int] = ()) -> list[tuple[int, float, list[int]]]:
        slope = _usual_slope(xs, heights)
        return _anomalies([y - slope * (x - xs[0]) for x, y in zip(xs, heights)], near, size, usual) if n >= 20 else []

    counts = Counter(ys)
    points_at_rest = max(counts.values())
    rest = min(y for y, count in counts.items() if count == points_at_rest)  # the most common value, and of several the lowest
    # a shop at night, a roof without the sun: nearly all other values lie on one side
    mostly_at_rest = bool(period) and 3 * points_at_rest >= n and min(sum(y > rest for y in ys), sum(y < rest for y in ys)) <= 0.05 * n
    day = week = 0
    days: dict[int, list[int]] = {}
    habits: dict[int, float] = {}
    if period:
        day = next((p for p, called in names.items() if called == "day" and period % p == 0), period)
        week = next((p for p, called in names.items() if called == "week" and names.get(day) == "day" and p <= n // 4), period)
        for i in moving:
            days.setdefault((ts[i].date() - ts[0].date()).days if has_time and names.get(day) == "day" else (positions[i] - positions[0]) // day, []).append(i)
        days = {number: some for number, some in days.items() if len(some) > 0.9 * day}
        if three_rounds and len(days) >= 12:
            habits = _habits(ys, positions, period, day, size, rest if mostly_at_rest else None)
            if sum(any(i in habits for i in some) for some in days.values()) < max(10, len(days) / 10):
                habits = {}
    # next to a strong rhythm, what is left without it can change by next to nothing
    slight = max(1e-9 * size, 0.01 * spread_of(ordered))
    # whole days are compared where most hours are at rest, or where something runs at some hours from one day on
    levels = _levels_of_days(ys, positions, week, days.values(), rest, size) if mostly_at_rest else []
    left, plain, spots = picked(xs), picked(adjusted), moving
    span = max(10, period or 0, n // 20)  # the points on each side that tell the levels before and after
    if len(levels) >= 12:
        left, plain, spots, span = [xs[i] for i, _ in levels], [level for _, level in levels], [i for i, _ in levels], max(10, len(levels) // 20)
    lasting = lasting_changes(left, plain, sensitivity, span)
    figures = _figures(lasting, left, plain, span, size, slight, out["digits"])
    first_of = {some[0]: some for some in days.values()}
    told = None
    if period and habits:
        busy = {phase for phase, some in _by_phase(ys, positions, period).items() if 5 * some.count(rest) < len(some)}
        # more of the same at the usual hours shows in what these hours usually bring; anything else in the means of the days
        if not (mostly_at_rest and 2 * sum(positions[i] % period in busy for i in habits) > len(habits)):
            told = _with_habits(xs, ys, positions, (period, day, week), days, habits, unusual, sensitivity, size, slight, out["digits"])
    if told:
        adjusted, strange, levels, figures = told
        spots, span = [i for i, _ in levels], max(10, len(levels) // 20)
    elif habits:  # usual at their hours, when a change of whole days has them on one side
        brought = [mean([habits.get(i, 0.0) for i in first_of[spot]]) for spot in spots] if len(levels) >= 12 else []
        if brought and _one_sided(brought, [change for change, _, _ in figures], span):
            strange = unusual(_without_season([y - habits.get(i, 0.0) for i, y in enumerate(ys)], positions, period or 1), habits)
        else:
            habits = {}
    if not habits:  # told point by point, when no change tells where they come from
        strange = unusual(adjusted if three_rounds else ys)
    odd = {i for _, _, event in strange for i in event}
    out["levels_of"] = f"whole {names.get(day, 'cycle')}s" if len(levels) >= 12 else None
    out["changes"], lasting = [], [change for change, _, _ in figures]
    for k, (change, old, new) in enumerate(figures):
        hours, per = None, 1
        if change.kind == "trend":
            per = 86400 if has_time else 1
        elif habits and has_time and names.get(day) == "day":
            hours = _hours(ys, positions, day, ([first_of[spots[j]] for j in side] for side in _sides(lasting, k, len(spots), span)), odd, size)
        out["changes"].append({"at": labels[spots[change.at]], "index": spots[change.at], "kind": change.kind, "before": old * per, "after": new * per,
                               "hours": hours and [f"{ts[i]:%H:%M}" for i in hours], "strength": change.strength})
    smooth, shape_of = ys, None
    part = max(1, n // 10)
    if period:  # whole cycles, in which the rhythm does not show
        part = period * min(max(1, round(part / period)), n // (2 * period))
    if n >= 20:
        out["anomalies"] = [{"at": labels[i], "value": ys[i], "z": z, "points": len(event)} for i, z, event in strange[:6]]
        out["anomaly_count"] = len(strange)
        # the shape is that of the whole series: a twenty-fifth of it is taken together, or one cycle when that is more
        if period:
            cycles = max(1, round(n / 25 / period))
            window, name = cycles * period, out["season"]["name"]
            course = _course(adjusted, positions, window, (event for _, _, event in strange))
            smooth = [v if abs(v) > 1e-12 * size else 0.0 for v in course]  # what is tiny next to the values is rounding
            shape_of = f"the mean over {(f'one {name}' if cycles == 1 else f'{cycles} {name}s') if name else f'{window} points'}"
        else:
            window = 2 * max(6, min(n // 50, 5000)) + 1
            smooth, shape_of = rolling_median(ys, window), f"the rolling median over {window} points"
        recent = part if period else max(5, part)
        if 2 * recent <= n:
            now, before = mean(ys[-recent:]), mean(ys[-2 * recent : -recent])
            out["recent"] = {"points": recent, "mean": now, "before": before,
                             "change": _change(now, before, size)}
    sample = range(0, n, math.ceil(n / 5000))  # of a curve without the rhythm, or of a running median
    if "trend" in out:
        if period and n >= 20:  # the slope of whole cycles: that of the points is 0 when most of them are
            inner = [i for i in sample if positions[0] <= positions[i] - window // 2 <= positions[-1] + 1 - window]
            slope = _slope([xs[i] for i in inner], [smooth[i] for i in inner], size)
            moved = slope * (xs[-1] - xs[0])
            out["trend"].update({"direction": "flat" if abs(moved) <= 0.5 * spread else "rising" if moved > 0 else "falling",
                                 "per_day": slope * 86400 if has_time else None, "per_step": slope if not has_time else None})
        head, tail = mean(ys[:part]), mean(ys[-part:])
        out["trend"].update({"points": part, "head_mean": head, "tail_mean": tail, "change": _change(tail, head, size)})
    if n >= 3:
        told_at: Sequence[int] = sample
        if len(days) >= 12 and names.get(day) == "day":  # the mean of whole days is told once for each day
            told_at = [i for i in range(n) if i == 0 or i == n - 1 or ts[i].date() != ts[i - 1].date()]
        keep = rdp([(xs[i], smooth[i]) for i in told_at], key_points, out["std"] / 20)
        out["shape"] = [(labels[told_at[k]], smooth[told_at[k]]) for k in keep]
        out["shape_of"] = shape_of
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


def _most_at(change: Mapping[str, Any]) -> str:
    """The hours from which most of a change comes, when it comes from some of them."""
    if not change.get("hours"):
        return ""
    first, last = change["hours"]
    return f" (most of it at {first}{f' to {last}' if last != first else ''})"


def _lines(profile: dict[str, Any], name: str, brevity: int = 0) -> list[str]:
    """The lines of the digest, the most important first. With more ``brevity`` the shape gets fewer points and
    then goes, fewer of the anomalies are listed, the recent change goes and the level loses its places."""
    n = profile["points"]

    def level(value: float) -> str:
        return fmt(value, profile["digits"])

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
            f"Level: mean {level(profile['mean'])}, median {level(profile['median'])}, std {fmt(profile['std'])}; "
            f"min {level(profile['min'])} at {profile['min_at']}; max {level(profile['max'])} at {profile['max_at']}; "
            f"first {level(profile['first'])}, last {level(profile['last'])}."
        )
    else:
        lines.append(f"Level: mean {level(profile['mean'])}, min {level(profile['min'])}, max {level(profile['max'])}.")
    pace, days = pace_of(profile)
    trend = profile.get("trend")
    if trend:
        rate = (trend["per_step"] if trend["per_day"] is None else trend["per_day"]) * days
        ends = f"last {trend['points']} points vs first {trend['points']}" if profile.get("season") else "last tenth vs first tenth"
        change = "" if math.isnan(trend["change"]) else f", {ends} {trend['change']:+.1%}"
        lines.append(f"Trend: {trend['direction']} (robust slope {fmt(rate)} per {pace}{change}).")
    if profile.get("season"):
        season = profile["season"]
        step = profile.get("step_seconds") if profile.get("regular") and not profile["repeated_times"] else None
        lines.append(f"Seasonality: repeats {_period_text(season, step)}, "
                     f"autocorrelation {season['strength']:.2f}.")
    if still := profile.get("unchanging"):
        longest = sorted(still, key=lambda s: -s["points"])[: 6 if brevity < 4 else 3 if brevity < 6 else 1]
        text = "; ".join(f"{level(s['value'])} from {s['from']} to {s['to']} ({s['points']:,} points)" for s in still if s in longest)
        more = len(still) - len(longest)
        lines.append(f"Unchanging: {text}" + (f"; {more} more" if more else "") + ".")
    changes = profile.get("changes", [])
    plainest = sorted(changes, key=lambda c: -c["strength"])[: 8 if brevity < 2 else 5 if brevity < 4 else 3 if brevity < 6 else 1]
    whole = f" (mean of {profile['levels_of']})" if profile.get("levels_of") else ""
    for kind, title, size, write in (("level", f"Level shifts{whole}", 1.0, level), ("trend", f"Trend changes (per {pace})", days, fmt)):
        told = [c for c in changes if c["kind"] == kind and c in plainest]
        more = sum(c["kind"] == kind for c in changes) - len(told)
        if told:
            text = "; ".join(f"at {c['at']} {write(c['before'] * size)} -> {write(c['after'] * size)}{_most_at(c)}" for c in told)
            lines.append(f"{title}: {text}" + (f"; {more} more" if more else "") + ".")
    if profile.get("anomalies"):
        listed = profile["anomalies"][:6 if brevity < 4 else 3 if brevity < 6 else 1]
        text = "; ".join(f"{a['at']} {level(a['value'])} (z {a['z']:+.1f})" for a in listed)
        more = profile["anomaly_count"] - len(listed)
        lines.append(f"Anomalies: {text}" + (f"; {more} more" if more > 0 else "") + ".")
    elif "anomalies" in profile:
        lines.append("Anomalies: none (robust z-score 5 or more).")
    if profile.get("recent") and brevity < 5:
        r = profile["recent"]
        change = "" if math.isnan(r["change"]) else f" ({r['change']:+.1%})"
        lines.append(f"Recent: last {r['points']} points mean {level(r['mean'])} vs {level(r['before'])} before{change}.")
    shape = profile.get("shape")
    if shape and brevity < 3:
        for _ in range(brevity):  # every second point, and always the last
            shape = [*shape[:-1:2], shape[-1]] if len(shape) > 4 else shape
        title = f"Shape of {profile['shape_of']}" if profile["shape_of"] else "Shape"
        lines.append(f"{title} ({len(shape)} key points): " + ", ".join(f"{at} {level(value)}" for at, value in shape) + ".")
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
