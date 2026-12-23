from __future__ import annotations

from .types import ProductSpec, SheetSpec, TemplateParams
from .numbers import EPS, PI, TWO, ZERO, floor, precise
from .types import Dimension, Flan, LayoutResult, Line, Zone, rectangle, require


class FlanGuillotine:
    code = "FLAN_GUILLOTINE"
    geometry = "rectangle"

    def supports(self, sheet: SheetSpec, product: ProductSpec) -> bool:
        return product.geometry == self.geometry and sheet.profile == "rect"

    @precise
    def layout(self, sheet: SheetSpec, product: ProductSpec, params: TemplateParams) -> LayoutResult:
        sw, sl = sheet.width, sheet.length
        hw, bbl = product.welding_height, product.blank_length
        t1, t2, band = params.t1, params.t2, product.reserve_band
        require(width=sw, length=sl, welding_height=hw, blank_length=bbl, t1=t1, t2=t2)
        n = params.n if params.n is not None else max(floor((sw - TWO * t1 + EPS) / hw), 0)
        m = params.m if params.m is not None else max(floor((sl - TWO * t2 + EPS) / bbl), 0)

        overlap = None
        if product.inside_diameter is not None:  # information only, never added to BBL
            overlap = bbl - PI * (product.inside_diameter + sheet.thickness)

        result = LayoutResult(self.code, self.geometry, rectangle(sw, sl))
        for k in range(1, n + 1):
            x0 = sw - t1 - k * hw
            for j in range(1, m + 1):
                y0 = t2 + (j - 1) * bbl
                result.flans.append(Flan(k, j, x0, y0, hw, bbl))
                result.zones += [Zone("welding_reserved", x0, y0, hw, band),
                                 Zone("welding_reserved", x0, y0 + bbl - band, hw, band)]
                if overlap is not None:
                    result.cut_lines.append(
                        Line("overlap", 0, (x0, y0 + overlap), (x0 + hw, y0 + overlap)))
                if product.cans_per_blank == 2:
                    mid = x0 + hw / TWO
                    result.cut_lines.append(Line("score", 0, (mid, y0), (mid, y0 + bbl)))
        for k in range(n + 1):  # first cut
            x = sw - t1 - k * hw
            result.cut_lines.append(Line("strip", k + 1, (x, ZERO), (x, sl)))
        for j in range(m + 1):  # second cut
            y = t2 + j * bbl
            result.cut_lines.append(Line("cross", j + 1, (ZERO, y), (sw, y)))

        width_residual, length_residual = sw - n * hw, sl - m * bbl
        right, used_y = sw - t1, t2 + m * bbl
        result.dimensions = [
            Dimension("SW", (ZERO, ZERO), (sw, ZERO), sw, "top"),
            Dimension("SL", (ZERO, ZERO), (ZERO, sl), sl, "left"),
            Dimension("Hw", (right - hw, t2), (right, t2), hw, "top"),
            Dimension("BBL", (right, t2), (right, t2 + bbl), bbl, "right"),
            Dimension("T1", (right, ZERO), (sw, ZERO), t1, "top"),
            Dimension("T1_rest", (ZERO, sl), (right - n * hw, sl), width_residual - t1, "bottom"),
            Dimension("T2", (sw, ZERO), (sw, t2), t2, "right"),
            Dimension("T2_rest", (sw, used_y), (sw, sl), length_residual - t2, "right"),
        ]
        result.info = {"n": n, "m": m, "cutters": (n + 1) + (m + 1),
                       "width_residual": width_residual,
                       "length_residual": length_residual, "overlap": overlap}
        return result
