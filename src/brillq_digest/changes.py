"""Lasting changes in a series: the places where one straight line is not enough.

The series is cut into straight pieces, at the places where they fit it best. Then the weakest cut is taken out, again
and again, until every cut that is left holds: two lines next to it fit much better than one line through both sides,
and the values move by a good part of their standard deviation. How much better depends on the noise. Where a value
hangs on the one before it, as in a share price, two lines fit better than one by chance, so more is asked there.
A jump can lie between two cuts that are so close that no third fits in. Where one cut does as well as they do and
all the others hold beside it, it takes their place.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from itertools import accumulate, pairwise
from typing import NamedTuple

from .stats import quantile, rolling_median

CUTS = 8  # at most
PLACES = 100  # tried first; then every place next to the best of them
FEWEST = 12  # points in which a change can be seen


class Rule(NamedTuple):
    """What a cut has to show. The gain is the logarithm of what one line leaves over what two lines leave. It is
    asked of a cut through the whole series; between short pieces, for which there are more places, it is more."""

    many: float  # the gain, times the number of points, when they do not hang together
    few: float  # the gain when they hang together so closely that they count as one
    move: float  # the distance between the one line and the two, in standard deviations of the series; the plainer
    # a change is, the smaller it may be: one that shows 16 times the gain that is asked, half as large


SENSITIVITY = {"low": Rule(22.0, 2.6, 0.3), "normal": Rule(16.0, 1.7, 0.2), "high": Rule(11.5, 1.3, 0.1)}


class Change(NamedTuple):
    at: int  # the first point after it
    kind: str  # "level" when the values jump, "trend" when they go on at another pace
    strength: float  # how many times over it shows what is asked; 1 is just enough


class _Lines:
    """The sums from which the best line through any part of the series follows at once."""

    def __init__(self, xs: Sequence[float], ys: Sequence[float]) -> None:
        self.n = n = len(ys)
        middle, level = math.fsum(xs) / n, math.fsum(ys) / n
        width, height = max(abs(x - middle) for x in xs) or 1.0, max(abs(y - level) for y in ys) or 1.0
        self.height = height
        self.px, self.py = [(x - middle) / width for x in xs], [(y - level) / height for y in ys]
        self.x, self.y = [0.0, *accumulate(self.px)], [0.0, *accumulate(self.py)]
        self.xx = [0.0, *accumulate(x * x for x in self.px)]
        self.xy = [0.0, *accumulate(x * y for x, y in zip(self.px, self.py))]
        self.yy = [0.0, *accumulate(y * y for y in self.py)]
        self.variance = self.spread(0, n)[2] / n
        # what rounding can leave: no line fits better than this
        self.rounding = 1e-9 * self.left(0, n) + n * (1e-9 * max(map(abs, ys)) / height) ** 2

    def spread(self, a: int, b: int) -> tuple[float, float, float]:
        """The sums of squares and products around the mean, of the points from a to b."""
        n, x, y = b - a, self.x[b] - self.x[a], self.y[b] - self.y[a]
        return self.xx[b] - self.xx[a] - x * x / n, self.xy[b] - self.xy[a] - x * y / n, self.yy[b] - self.yy[a] - y * y / n

    def left(self, a: int, b: int) -> float:
        """The squares that the best line through the points from a to b leaves."""
        xx, xy, yy = self.spread(a, b)
        return max(yy - (xy * xy / xx if xx > 1e-12 else 0.0), 0.0)

    def split(self, a: int, cut: int, b: int) -> float:
        """The squares that two lines leave."""
        return self.left(a, cut) + self.left(cut, b)

    def pieces(self, ends: Sequence[int]) -> float:
        """The squares that a line for each piece leaves."""
        return sum(self.left(a, b) for a, b in pairwise(ends))

    def jump(self, a: int, cut: int, b: int) -> float:
        """The squares that two parallel lines leave."""
        (xx, xy, yy), (xx2, xy2, yy2) = self.spread(a, cut), self.spread(cut, b)
        return yy + yy2 - ((xy + xy2) ** 2 / (xx + xx2) if xx + xx2 > 1e-12 else 0.0)

    def bend(self, a: int, cut: int, b: int) -> float:
        """The squares that one line with a corner leaves."""
        n, m, corner = b - a, b - cut, self.px[cut]
        x, y = self.x[b] - self.x[cut], self.y[b] - self.y[cut]
        past = x - m * corner  # how far the points after the corner are past it, added up
        squares = self.xx[b] - self.xx[cut]
        own = squares - 2 * corner * x + m * corner * corner - past * past / n
        with_x = squares - corner * x - past * (self.x[b] - self.x[a]) / n
        with_y = self.xy[b] - self.xy[cut] - corner * y - past * (self.y[b] - self.y[a]) / n
        xx, xy, _ = self.spread(a, b)
        if xx > 1e-12:
            own, with_y = own - with_x * with_x / xx, with_y - with_x * xy / xx
        return max(self.left(a, b) - (with_y * with_y / own if own > 1e-12 else 0.0), 0.0)

    def apart(self, a: int, b: int) -> list[float]:
        """How far each point from a to b is from the best line."""
        xx, xy, _ = self.spread(a, b)
        slope = xy / xx if xx > 1e-12 else 0.0
        base = (self.y[b] - self.y[a] - slope * (self.x[b] - self.x[a])) / (b - a)
        return [y - base - slope * x for x, y in zip(self.px[a:b], self.py[a:b])]


def _best(leaves: Callable[[int, int, int], float], a: int, b: int, least: int) -> int:
    """The cut between a and b that leaves the fewest squares: first in steps, then next to the best of them."""
    first, last = a + least, b - least
    step = max(1, (last - first) // 60)
    near = min(range(first, last + 1, step), key=lambda cut: leaves(a, cut, b))
    return min(range(max(first, near - step), min(last, near + step) + 1), key=lambda cut: leaves(a, cut, b))


def _settle(lines: _Lines, cuts: list[int], least: int) -> list[int]:
    """Every cut at its best place between its neighbours."""
    for _ in range(2):
        for i in range(len(cuts)):
            cuts[i] = _best(lines.split, [0, *cuts][i], [*cuts, lines.n][i + 1], least)
    return cuts


def _first_cuts(lines: _Lines, most: int, least: int) -> list[int]:
    """The ``most`` cuts that leave the fewest squares, at least ``least`` points apart, on a grid of places."""
    step = math.ceil(lines.n / PLACES)
    places = [*range(0, lines.n - step + 1, step), lines.n]
    cost = [[lines.left(a, b) if b - a >= least else math.inf for a in places[:j]] for j, b in enumerate(places)]
    best = [0.0, *(costs[0] for costs in cost[1:])]
    before: list[list[int]] = []
    for _ in range(most):
        row, back = [math.inf] * len(places), [0] * len(places)
        for j in range(2, len(places)):
            sums = [a + b for a, b in zip(best[1:j], cost[j][1:])]
            row[j] = min(sums)
            back[j] = sums.index(row[j]) + 1
        before.append(back)
        best = row
    cuts, j = [], len(places) - 1
    for back in reversed(before):
        j = back[j]
        cuts.append(places[j])
    return _settle(lines, cuts[::-1], least)


def _strength(lines: _Lines, without: Sequence[int], ends: Sequence[int], rule: Rule) -> float:
    """How many times over a cut shows what is asked of it. ``ends`` are those of the pieces around it, ``without`` those
    of the pieces that are there when it is not."""
    n, one, two = ends[-1] - ends[0], lines.pieces(without), lines.pieces(ends)
    gain = math.log((one + lines.rounding) / (two + lines.rounding))
    move = math.sqrt(max(one - two, 0.0) / n / lines.variance)
    hanging = 0.0  # how closely a value hangs on the one before it: the correlation of what the lines leave
    if two > lines.rounding:
        hanging = sum(p * q for a, b in pairwise(ends) for p, q in pairwise(lines.apart(a, b))) / two
        hanging = min(max((hanging + 4 / n) / max(1 - 8 / n, 0.25), 0.0), 1.0)  # the lines take a part of it away
        hanging = min(hanging + 1.3 * math.sqrt((1 - hanging * hanging) / n) + 1.3 / n, 1.0)  # and it is an estimate
    alone = max(n - 6, 0) * (1 - hanging) / (1 + hanging)  # as many points that do not hang together tell as much
    places = math.log(lines.n / n)
    many, few = rule.many + 2.1 * places, rule.few + 0.33 * places
    plain = gain * (alone + many / few) / many
    return min(plain, move / rule.move * max(plain, 1.0) ** 0.25)


def _strengths(lines: _Lines, cuts: Sequence[int], rule: Rule) -> list[float]:
    return [_strength(lines, [a, b], [a, cut, b], rule) for a, cut, b in zip([0, *cuts], cuts, [*cuts[1:], lines.n])]


def _joined(lines: _Lines, cuts: list[int], least: int, rule: Rule) -> list[int] | None:
    """The cuts with one in the place of two, when two are so close that no third fits between them, one does as well
    and all the others hold beside it."""
    for i, (a, cut, other, b) in enumerate(zip([0, *cuts], cuts, cuts[1:], [*cuts[2:], lines.n])):
        if other - cut < 2 * least:
            one = _best(lines.split, a, b, least)
            if _strength(lines, [a, one, b], [a, cut, other, b], rule) < 1:
                fewer = _settle(lines, [*cuts[:i], one, *cuts[i + 2 :]], least)
                if min(_strengths(lines, fewer, rule)) >= 1:
                    return fewer
    return None


def _calm(values: Sequence[float]) -> list[float]:
    """The values, those far from the ones around them put back among them: a spike is no lasting change."""
    window = 2 * max(2, min(len(values) // 20, 50)) + 1
    middles = rolling_median(values, window)
    apart = [abs(v - m) for v, m in zip(values, middles)]
    usual, around = quantile(sorted(apart), 0.5), rolling_median(apart, window)
    return [m if d > 5 * 1.4826 * max(usual, near) > 0 else v for v, m, d, near in zip(values, middles, apart, around)]


def from_pieces(xs: Sequence[float], ys: Sequence[float], changes: Sequence[Change]) -> list[float]:
    """How far each value is from the straight piece between the changes on which it lies."""
    lines = _Lines(xs, ys)
    return [d * lines.height for a, b in pairwise([0, *(change.at for change in changes), lines.n]) for d in lines.apart(a, b)]


def lasting_changes(xs: Sequence[float], ys: Sequence[float], sensitivity: str = "normal") -> list[Change]:
    """The lasting changes of level and of trend, in their order. ``xs`` are the places of the values in time."""
    if sensitivity not in SENSITIVITY:
        raise ValueError(f"the sensitivity is one of {', '.join(SENSITIVITY)}, not {sensitivity!r}")
    rule, n = SENSITIVITY[sensitivity], len(ys)
    if n < FEWEST:
        return []
    step = math.ceil(n / 2000) if n > 4000 else 1  # in a long series, points are taken together
    if step > 1:
        parts = range(0, n - step + 1, step)
        lines = _Lines([math.fsum(xs[i : i + step]) / step for i in parts], _calm([quantile(sorted(ys[i : i + step]), 0.5) for i in parts]))
    else:
        lines = _Lines(xs, _calm(ys))
    if lines.left(0, lines.n) <= 2 * lines.rounding:
        return []
    least = max(4, lines.n // 25)
    cuts = _first_cuts(lines, min(CUTS, lines.n // least - 1), least)
    strengths: list[float] = []
    while cuts:
        strengths = _strengths(lines, cuts, rule)
        if min(strengths) < 1:
            del cuts[strengths.index(min(strengths))]
            _settle(lines, cuts, least)
        elif (fewer := _joined(lines, cuts, least, rule)) is not None:
            cuts = fewer
        else:
            break
    found: list[Change] = []
    a = 0
    for cut, b, strength in zip(cuts, [*cuts[1:], lines.n], strengths):
        at, kind = cut * step, "level"
        if lines.bend(a, cut, b) < lines.jump(a, cut, b):  # a corner shows its place better than two lines that need not meet
            kind, corner = "trend", _best(lines.bend, a, b, least)
            if lines.bend(a, corner, b) <= 1.25 * lines.split(a, cut, b) + lines.rounding:
                cut, at = corner, corner * step
        elif step > 1:
            first, last = max(a, cut - 20) * step, min(b, cut + 20) * step
            at = first + _best(_Lines(xs[first:last], _calm(ys[first:last])).split, 0, last - first, 2)
        found.append(Change(at, kind, strength))
        a = cut
    return found
