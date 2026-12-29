from __future__ import annotations

from decimal import Decimal

from .types import ProductSpec, SheetSpec, TemplateParams
from .numbers import EPS, SQRT3, TWO, ZERO, fit, floor, precise
from .types import Dimension, Disc, EngineError, LayoutResult, rectangle, require


def _inputs(product: ProductSpec, params: TemplateParams) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal]:
    d, g = product.blank_diameter, params.web
    ms, mt = params.margin_side, params.margin_top
    require(blank_diameter=d, web=g, margin_side=ms, margin_top=mt)
    return d, g, ms, mt, d + g


def _dimensions(d: Decimal, g: Decimal, ms: Decimal, mt: Decimal, px: Decimal, py: Decimal, first: Disc, origin_x: Decimal) -> list[Dimension]:
    """Dimensions common to all disc layouts, anchored on the first disc."""
    x, y = first.x, first.y
    return [
        Dimension("D", (x - d / TWO, y), (x + d / TWO, y), d, "inside"),
        Dimension("px", (x, y), (x + px, y), px, "top"),
        Dimension("py", (x, y), (x, y + py), py, "left"),
        Dimension("g", (x + d / TWO, y), (x + d / TWO + g, y), g, "inside"),
        Dimension("ms", (origin_x, y), (origin_x + ms, y), ms, "inside"),
        Dimension("mt", (x, ZERO), (x, mt), mt, "inside"),
    ]


class _DiscStrategy:
    geometry = "disc"

    def supports(self, sheet: SheetSpec, product: ProductSpec) -> bool:
        return product.geometry == self.geometry


class StaggeredScroll(_DiscStrategy):
    code = "STAGGERED_SCROLL"

    def supports(self, sheet: SheetSpec, product: ProductSpec) -> bool:
        return super().supports(sheet, product) and sheet.profile == "scroll"

    @precise
    def layout(self, sheet: SheetSpec, product: ProductSpec, params: TemplateParams) -> LayoutResult:
        d, g, ms, mt, px = _inputs(product, params)
        h, ws = sheet.height, sheet.mean_width
        require(height=h, mean_width=ws)
        py = SQRT3 / TWO * px
        depth = params.scroll_depth or sheet.scroll_depth or px / TWO
        # The shifted rows start at px/2, their edge at the scroll depth. A blank whose half
        # pitch is shorter than the depth would cross that edge: move every row right by the
        # difference. Layouts that already keep the edge clearance are left where they were.
        clearance = params.min_edge_clearance or ZERO
        offset = depth - px / TWO if ms + px / TWO - depth < clearance else ZERO
        cols = params.columns if params.columns is not None else fit(ws - TWO * ms - d - offset, px)
        rows = params.rows if params.rows is not None else fit(h - TWO * mt - d, py)
        if cols < 1 or rows < 1:
            raise EngineError("E-GEOM-OUT", "No blank fits on this sheet")

        flat = py - depth / SQRT3
        left, discs = [], []
        for i in range(rows):
            y = mt + d / TWO + i * py
            shift = px / TWO if i % 2 == 0 else ZERO
            discs += [Disc(i, k, offset + ms + d / TWO + k * px + shift, y, d) for k in range(cols)]
            x_left = depth if i % 2 == 0 else ZERO
            top = ZERO if i == 0 else y - flat / TWO
            bottom = h if i == rows - 1 else y + flat / TWO
            left += [(x_left, top), (x_left, bottom)]
        outline = left + [(x + ws, y) for x, y in reversed(left)]

        result = LayoutResult(self.code, self.geometry, outline, discs=discs)
        bounding = ws + depth
        first = discs[0]
        result.dimensions = [
            Dimension("Ws", (depth, ZERO), (depth + ws, ZERO), ws, "top"),
            Dimension("H", (ZERO, ZERO), (ZERO, h), h, "left"),
            Dimension("B", (ZERO, h), (bounding, h), bounding, "bottom"),
            Dimension("d", (ZERO, h), (depth, h), depth, "bottom"),
        ] + _dimensions(d, g, ms, mt, px, py, first, depth)
        result.info = {
            "columns": cols, "rows": rows, "pitch_x": px, "pitch_y": py,
            "scroll_depth": depth, "flat": flat, "first_edge": left[1][1] - left[0][1],
            "last_edge": left[-1][1] - left[-2][1]}
        return result


class StaggeredRect(_DiscStrategy):
    code = "STAGGERED_RECT"

    @precise
    def layout(self, sheet: SheetSpec, product: ProductSpec, params: TemplateParams) -> LayoutResult:
        d, g, ms, mt, px = _inputs(product, params)
        w, length = sheet.disc_wl
        require(width=w, length=length)
        py = SQRT3 / TWO * px

        options = []
        for across, along in ((w, length), (length, w)):
            rows = fit(across - TWO * mt - d, py)
            full = fit(along - TWO * ms - d, px)
            short = fit(along - TWO * ms - d - px / TWO, px)
            total = (rows + 1) // 2 * full + rows // 2 * short
            options.append((total, rows, full, short))
        turned = options[1][0] > options[0][0]  # tie: the first
        total, rows, full, short = options[int(turned)]
        if total < 1:
            raise EngineError("E-GEOM-OUT", "No blank fits on this sheet")

        result = LayoutResult(self.code, self.geometry, rectangle(length, w))
        for i in range(rows):
            odd = i % 2 == 1  # unshifted row first
            for k in range(short if odd else full):
                u = ms + d / TWO + k * px + (px / TWO if odd else ZERO)
                v = mt + d / TWO + i * py
                x, y = (v, u) if turned else (u, v)
                result.discs.append(Disc(i, k, x, y, d))
        first = result.discs[0]
        result.dimensions = [
            Dimension("L", (ZERO, ZERO), (length, ZERO), length, "top"),
            Dimension("W", (ZERO, ZERO), (ZERO, w), w, "left"),
        ]
        if turned:  # build in (along, across) axes, then transpose
            swapped = Disc(first.i, first.k, first.y, first.x, d)
            sides = {"top": "left", "left": "top", "inside": "inside"}
            result.dimensions += [
                Dimension(x.id, x.start[::-1], x.end[::-1], x.value, sides[x.side])
                for x in _dimensions(d, g, ms, mt, px, py, swapped, ZERO)]
        else:
            result.dimensions += _dimensions(d, g, ms, mt, px, py, first, ZERO)
        result.info = {"columns": full, "rows": rows, "pitch_x": px, "pitch_y": py,
                       "orientation": "turned" if turned else "normal"}
        return result


class StraightGrid(_DiscStrategy):
    code = "STRAIGHT_GRID"

    @precise
    def layout(self, sheet: SheetSpec, product: ProductSpec, params: TemplateParams) -> LayoutResult:
        d, g, ms, mt, px = _inputs(product, params)
        w, length = sheet.disc_wl
        require(width=w, length=length)
        cols = params.columns if params.columns is not None else max(
            floor((length - TWO * ms + g + EPS) / px), 0)
        rows = params.rows if params.rows is not None else max(
            floor((w - TWO * mt + g + EPS) / px), 0)
        if cols < 1 or rows < 1:
            raise EngineError("E-GEOM-OUT", "No blank fits on this sheet")
        discs = [Disc(i, k, ms + d / TWO + k * px, mt + d / TWO + i * px, d)
                 for i in range(rows) for k in range(cols)]
        result = LayoutResult(self.code, self.geometry, rectangle(length, w), discs=discs)
        result.dimensions = [
            Dimension("L", (ZERO, ZERO), (length, ZERO), length, "top"),
            Dimension("W", (ZERO, ZERO), (ZERO, w), w, "left"),
        ] + _dimensions(d, g, ms, mt, px, px, discs[0], ZERO)
        result.info = {"columns": cols, "rows": rows, "pitch_x": px, "pitch_y": px}
        return result
