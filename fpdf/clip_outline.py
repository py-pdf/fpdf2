"""
Rewrite the outline of a clipping shape, so that it can be combined with other ones.

The contents of this module are internal to fpdf2, and not part of the public API.

A PDF clipping path has a single rule, nonzero or evenodd, for all its subpaths. So, to
clip with the area covered by any of several shapes, each of them must cover its own area
under the same rule, whatever its own one. They do with the nonzero rule once no shape
winds in the negative direction around any point: nothing can then cancel out.
"""

import logging
import math
import re
from collections import Counter, defaultdict
from functools import lru_cache, partial
from itertools import islice
from typing import Iterator, Optional

from .drawing_primitives import force_nodocument
from .enums import IntersectionRule
from .util import number_to_str

LOGGER = logging.getLogger(__name__)

Coords = tuple[float, float]
# A line has 2 points, and a cubic Bézier curve has 4
Segment = tuple[Coords, ...]
Edge = tuple[Coords, Coords]

_TOKEN_RE = re.compile(r"[^\s]+")
# How many lines stand for a curve when looking for intersections
_LINES_PER_CURVE = 32
# An outline that needs more comparisons between edges than this is left as it is
_MAX_COMPARISONS = 300_000
# Intersections are rounded to this number of decimals, so that edges that meet in the same
# point are all cut there; numbers have 4 decimals in a PDF
_DECIMALS = 6
_MAX_PASSES = 5


class _TooComplex(Exception):
    pass


@lru_cache(maxsize=128)
@force_nodocument
def outline_for_union(path: str, rule: IntersectionRule) -> str:
    """
    The path, given as PDF operators, changed so that with the nonzero rule it covers the
    area it covers with the given rule, and never winds in the negative direction.

    A path that already does is returned unchanged. Otherwise its contours are reversed
    or removed as needed, and keep their curves, unless contours meet: the result is then
    the boundary of the area, where lines replace the curves.
    """
    contours = parse_contours(path)
    if not contours:
        return path
    try:
        return _outline(path, contours, rule)
    except _TooComplex:
        LOGGER.warning(
            "A shape of a <clipPath> is too complex to be combined with the other ones:"
            " the clipped area may be incorrect"
        )
        return path


def _outline(path: str, contours: list[list[Segment]], rule: IntersectionRule) -> str:
    flat = [list(flatten(contour)) for contour in contours]
    edges = [edge for contour in flat for edge in contour]
    cuts = _cuts(edges)
    if cuts is None:
        # No contour meets another one, nor itself: one edge tells for all of it
        sides = _Sides(edges, rule)
        kept: list[list[Segment]] = []
        for contour, lines in zip(contours, flat):
            left, right = sides.of(max(lines, key=_length))
            if left and not right:
                kept.append(contour)
            elif right and not left:
                kept.append([segment[::-1] for segment in reversed(contour)])
        if kept == contours:
            return path
        return " ".join(_render(contour) for contour in kept)

    pieces = edges
    for _ in range(_MAX_PASSES):
        pieces = _split(pieces, cuts)
        # a rounded intersection may be on another edge, next to this one
        cuts = _cuts(pieces)
        if not cuts:
            break
    sides = _Sides(pieces, rule)
    following: dict[Coords, list[Coords]] = defaultdict(list)
    for a, b in {(min(piece), max(piece)) for piece in pieces}:
        left, right = sides.of((a, b))
        if left and not right:
            following[a].append(b)
        elif right and not left:
            following[b].append(a)
    return " ".join(_render(loop) for loop in _loops(following))


def _split(edges: list[Edge], cuts: dict[int, set[Coords]]) -> list[Edge]:
    pieces: list[Edge] = []
    for index, (start, end) in enumerate(edges):
        points = sorted(cuts.get(index, ()), key=partial(math.dist, start))
        points = [start, *points, end]
        pieces.extend((a, b) for a, b in zip(points, points[1:]) if a != b)
    return pieces


def _loops(following: dict[Coords, list[Coords]]) -> Iterator[list[Segment]]:
    """Join the directed edges into closed contours."""
    for start in sorted(following):
        while following[start]:
            loop: list[Segment] = []
            point = start
            while following.get(point):
                end = following[point].pop()
                loop.append((point, end))
                point = end
                if point == start:
                    break
            yield loop


def _length(edge: Edge) -> float:
    return math.dist(*edge)


def parse_contours(path: str) -> list[list[Segment]]:
    """The closed contours of a path; none if it has an operator that is not expected."""
    contours: list[list[Segment]] = []
    contour: list[Segment] = []
    numbers: list[float] = []
    start = point = (0.0, 0.0)

    def line_to(end: Coords) -> None:
        nonlocal point
        if end != point:
            contour.append((point, end))
        point = end

    def close() -> None:
        # filling and clipping close each contour
        nonlocal contour
        line_to(start)
        if contour:
            contours.append(contour)
        contour = []

    for token in _TOKEN_RE.findall(path):
        if token == "m":
            close()
            start = point = (numbers[0], numbers[1])
        elif token == "l":
            line_to((numbers[0], numbers[1]))
        elif token == "c":
            points = list(zip(numbers[::2], numbers[1::2]))
            if {point} != set(points):
                contour.append((point, *points))
            point = points[-1]
        elif token == "re":
            close()
            left, right = numbers[0], numbers[0] + numbers[2]
            bottom, top = numbers[1], numbers[1] + numbers[3]
            start = point = (left, bottom)
            line_to((right, bottom))
            line_to((right, top))
            line_to((left, top))
            close()
        elif token == "h":
            close()
        else:
            try:
                numbers.append(float(token))
            except ValueError:
                return []
            continue
        numbers = []
    close()
    return contours


def _render(contour: list[Segment]) -> str:
    def text(points: Segment) -> str:
        return " ".join(number_to_str(value) for point in points for value in point)

    operators = [f"{text(contour[0][:1])} m"]
    for segment in contour:
        operators.append(f"{text(segment[1:])} {'l' if len(segment) == 2 else 'c'}")
    return " ".join(operators) + " h"


def flatten(contour: list[Segment]) -> Iterator[Edge]:
    for segment in contour:
        if len(segment) == 2:
            yield (segment[0], segment[1])
            continue
        p0, p1, p2, p3 = segment
        previous = p0
        for step in range(1, _LINES_PER_CURVE + 1):
            t = step / _LINES_PER_CURVE
            u = 1 - t
            a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
            point = (
                (
                    a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1],
                )
                if step < _LINES_PER_CURVE
                else p3
            )
            if point != previous:
                yield (previous, point)
            previous = point


class _Bands:
    """The edges that span each band of an axis, to only compare those close together."""

    def __init__(self, edges: list[Edge], axis: int) -> None:
        self.axis = axis
        values = [point[axis] for edge in edges for point in edge]
        self.start = min(values)
        spans = sum(abs(a[axis] - b[axis]) for a, b in edges)
        self.size = max(max(values) - self.start, spans) / len(edges) or 1.0
        self.bands: dict[int, list[int]] = defaultdict(list)
        for index, edge in enumerate(edges):
            first, last = self.range_of(edge)
            for band in range(first, last + 1):
                self.bands[band].append(index)

    def band_of(self, value: float) -> int:
        return int((value - self.start) / self.size)

    def range_of(self, edge: Edge) -> tuple[int, int]:
        first, last = sorted(self.band_of(point[self.axis]) for point in edge)
        return first, last


def _cuts(edges: list[Edge]) -> Optional[dict[int, set[Coords]]]:
    """
    The points where each edge meets other ones between its ends, or None if the contours
    do not meet at all, not even at their ends.
    """
    cuts: dict[int, set[Coords]] = defaultdict(set)
    bands = _Bands(edges, 1)
    firsts = [bands.range_of(edge)[0] for edge in edges]
    lefts = [min(a[0], b[0]) for a, b in edges]
    rights = [max(a[0], b[0]) for a, b in edges]
    comparisons = 0
    for band, indexes in bands.bands.items():
        indexes.sort(key=lefts.__getitem__)
        for position, i in enumerate(indexes, 1):
            for j in islice(indexes, position, None):
                comparisons += 1
                if lefts[j] > rights[i]:
                    break
                # two edges may share several bands
                if max(firsts[i], firsts[j]) == band:
                    _cut(edges, i, j, cuts)
            if comparisons > _MAX_COMPARISONS:
                raise _TooComplex
    starts = Counter(start for start, _ in edges)
    if not cuts and max(starts.values()) == 1:
        return None
    return cuts


def _cut(edges: list[Edge], i: int, j: int, cuts: dict[int, set[Coords]]) -> None:
    (a, b), (c, d) = edges[i], edges[j]
    if (
        max(a[0], b[0]) < min(c[0], d[0])
        or max(c[0], d[0]) < min(a[0], b[0])
        or max(a[1], b[1]) < min(c[1], d[1])
        or max(c[1], d[1]) < min(a[1], b[1])
    ):
        return
    # An end of an edge on the other edge
    touching = False
    for index, (start, end), points in ((i, (a, b), (c, d)), (j, (c, d), (a, b))):
        for point in points:
            if point in (start, end):
                touching = True
            elif _is_between(point, start, end):
                cuts[index].add(point)
                touching = True
    if touching:
        return
    ab = (b[0] - a[0], b[1] - a[1])
    cd = (d[0] - c[0], d[1] - c[1])
    cross = ab[0] * cd[1] - ab[1] * cd[0]
    if not cross:
        return
    ac = (c[0] - a[0], c[1] - a[1])
    t = (ac[0] * cd[1] - ac[1] * cd[0]) / cross
    u = (ac[0] * ab[1] - ac[1] * ab[0]) / cross
    if 0 < t < 1 and 0 < u < 1:
        point = (
            round(a[0] + t * ab[0], _DECIMALS),
            round(a[1] + t * ab[1], _DECIMALS),
        )
        for index in (i, j):
            if point not in edges[index]:
                cuts[index].add(point)


def _is_between(point: Coords, start: Coords, end: Coords) -> bool:
    dx, dy = end[0] - start[0], end[1] - start[1]
    px, py = point[0] - start[0], point[1] - start[1]
    square = dx * dx + dy * dy
    return (
        abs(dx * py - dy * px) <= 10**-_DECIMALS * math.sqrt(square)
        and 0 < px * dx + py * dy < square
    )


class _Sides:
    """Tell if the areas at the left and at the right of an edge are inside the path."""

    def __init__(self, edges: list[Edge], rule: IntersectionRule) -> None:
        self.edges = edges
        self.evenodd = rule is IntersectionRule.EVENODD
        self.bands = (_Bands(edges, 0), _Bands(edges, 1))
        self.comparisons = 0

    def of(self, edge: Edge) -> tuple[bool, bool]:
        """With the y axis going up; on a page, left and right are then swapped."""
        (ax, ay), (bx, by) = edge
        # Follow a ray from the middle of the edge, along the axis it is the least
        # parallel to: y=0 and x=1, or the opposite, which mirrors the directions
        axis = 1 if abs(by - ay) >= abs(bx - ax) else 0
        other = 1 - axis
        middle = ((ax + bx) / 2, (ay + by) / 2)
        ends = {edge[0], edge[1]}
        beyond = on_edge = 0
        bands = self.bands[axis]
        indexes = bands.bands[bands.band_of(middle[axis])]
        self.comparisons += len(indexes)
        if self.comparisons > _MAX_COMPARISONS:
            raise _TooComplex
        for index in indexes:
            start, end = self.edges[index]
            if (start[axis] <= middle[axis]) == (end[axis] <= middle[axis]):
                continue
            direction = 1 if end[axis] > start[axis] else -1
            if start in ends and end in ends:
                on_edge += direction
                continue
            t = (middle[axis] - start[axis]) / (end[axis] - start[axis])
            if start[other] + t * (end[other] - start[other]) > middle[other]:
                beyond += direction
        far, near = self._is_inside(beyond), self._is_inside(beyond + on_edge)
        # the ray leaves from the right of an edge that goes up, or from the left of an
        # edge that goes to the right
        goes_up = edge[1][axis] > edge[0][axis]
        return (near, far) if goes_up == (axis == 1) else (far, near)

    def _is_inside(self, winding: int) -> bool:
        return bool(winding % 2 if self.evenodd else winding)
