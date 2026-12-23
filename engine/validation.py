"""Geometry checks (requirements §9.4). An empty list means the layout is valid."""
from __future__ import annotations

from typing import Any, Iterable, Iterator
from .types import LayoutResult, Point, ProductSpec, SheetSpec, TemplateParams
Segment = tuple[Point, Point]
from collections import defaultdict
from decimal import Decimal

from .numbers import EPS, TWO, ZERO, floor, precise
from .types import Issue


def _segments(outline: list[Point]) -> list[Segment]:
    return list(zip(outline, outline[1:] + outline[:1]))


def _inside(x: Decimal, y: Decimal, segments: list[Segment]) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in segments:
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _distance_squared(x: Decimal, y: Decimal, start: Point, end: Point) -> Decimal:
    (x1, y1), (x2, y2) = start, end
    dx, dy = x2 - x1, y2 - y1
    length = dx * dx + dy * dy
    t = max(ZERO, min(Decimal(1), ((x - x1) * dx + (y - y1) * dy) / length)) if length else ZERO
    return (x - x1 - t * dx) ** 2 + (y - y1 - t * dy) ** 2


def shoelace(outline: list[Point]) -> Decimal:
    return abs(sum((a[0] * b[1] - b[0] * a[1] for a, b in _segments(outline)), ZERO)) / TWO


def _neighbour_pairs(items: Iterable[Any], cell: Decimal) -> Iterator[tuple[Any, Any]]:
    """Grid lookup, so the overlap check stays linear in the number of blanks."""
    grid: defaultdict[tuple[int, int], list[Any]] = defaultdict(list)
    for item in items:
        cx, cy = floor(item.x / cell), floor(item.y / cell)
        for gx in (cx - 1, cx, cx + 1):
            for gy in (cy - 1, cy, cy + 1):
                for other in grid.get((gx, gy), ()):
                    yield other, item
        grid[cx, cy].append(item)


def _check_flans(result: LayoutResult, sheet: SheetSpec, product: ProductSpec, params: TemplateParams) -> tuple[int, int, int]:
    outside = sum(
        1 for f in result.flans
        if f.x < params.t1 - EPS or f.y < params.t2 - EPS
        or f.x + f.w > sheet.width - params.t1 + EPS
        or f.y + f.h > sheet.length - params.t2 + EPS)
    overlaps = 0
    if result.flans:
        cell = max(product.welding_height, product.blank_length)
        overlaps = sum(
            1 for a, b in _neighbour_pairs(result.flans, cell)
            if min(a.x + a.w, b.x + b.w) - max(a.x, b.x) > EPS
            and min(a.y + a.h, b.y + b.h) - max(a.y, b.y) > EPS)
    # Unknown rolling direction means the drawing convention: parallel to SL.
    along = "w" if sheet.rolling_direction == "width" else "h"
    grain = sum(1 for f in result.flans
                if abs(getattr(f, along) - product.blank_length) > EPS)
    return outside, overlaps, grain


def _check_discs(result: LayoutResult, product: ProductSpec, params: TemplateParams) -> tuple[int, int, int]:
    segments = _segments(result.outline)
    radius = product.blank_diameter / TWO
    limit = (radius + params.min_edge_clearance - EPS) ** 2
    outside = sum(
        1 for c in result.discs
        if not _inside(c.x, c.y, segments)
        or any(_distance_squared(c.x, c.y, a, b) < limit for a, b in segments))
    pitch = product.blank_diameter + params.web
    minimum = (pitch - EPS) ** 2
    overlaps = sum(1 for a, b in _neighbour_pairs(result.discs, pitch)
                   if (a.x - b.x) ** 2 + (a.y - b.y) ** 2 < minimum)
    return outside, overlaps, 0


@precise
def validate(result: LayoutResult, sheet: SheetSpec, product: ProductSpec, params: TemplateParams) -> list[Issue]:
    if result.geometry == "rectangle":
        outside, overlaps, grain = _check_flans(result, sheet, product, params)
    else:
        outside, overlaps, grain = _check_discs(result, product, params)

    issues = []
    for code, message, number in (
            ("E-GEOM-OUT", "Blank outside the usable sheet area", outside),
            ("E-GEOM-OVERLAP", "Blanks closer than allowed", overlaps),
            ("E-GRAIN", "BBL is not parallel to the rolling direction", grain)):
        if number:
            issues.append(Issue(code, message, number))
    if (result.strategy == "STAGGERED_SCROLL"
            and abs(shoelace(result.outline) - sheet.area) > EPS):
        issues.append(Issue("E-AREA", "Scroll outline area differs from Ws × H"))
    if (params.drawing_validated and params.expected_count is not None
            and result.count != params.expected_count):
        issues.append(Issue("E-COUNT", f"Expected {params.expected_count}, got {result.count}"))
    return issues
