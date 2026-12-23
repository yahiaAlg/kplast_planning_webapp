"""Area balance and quantities (requirements §9.5)."""
from __future__ import annotations

from typing import Any
from .types import LayoutResult, ProductSpec, SheetSpec
from decimal import ROUND_HALF_UP, Decimal

from .numbers import EPS, PI, SQRT3, TWO, ceil, precise
from .types import EngineError

STEEL_DENSITY = Decimal("7850")  # kg/m³
STAGGERED = ("STAGGERED_SCROLL", "STAGGERED_RECT")


@precise
def area_balance(result: LayoutResult, sheet: SheetSpec, product: ProductSpec) -> tuple[dict[str, Any], Decimal]:
    """Areas in mm², utilization in %. The categories close on the sheet area."""
    total, count = sheet.area, result.count
    if result.geometry == "rectangle":
        hw = product.welding_height
        used = count * hw * product.blank_length
        areas = {"sheet": total, "product": used,
                 # part of the product, not waste (BR-05)
                 "welding_reserved": count * TWO * product.reserve_band * hw,
                 "trim": total - used}
        parts: tuple[str, ...] = ("product", "trim")
    else:
        disc = PI * product.blank_diameter ** 2 / 4
        px = result.info["pitch_x"]
        cell = SQRT3 / TWO * px * px if result.strategy in STAGGERED else px * px
        used = count * disc
        loss = total - used
        skeleton = min(loss, count * (cell - disc))
        areas = {"sheet": total, "product": used, "skeleton": skeleton,
                 "edge_trim": loss - skeleton}
        parts = ("product", "skeleton", "edge_trim")
    if abs(sum(areas[p] for p in parts) - total) > EPS or any(areas[p] < 0 for p in parts):
        raise EngineError("E-AREA", "The area balance does not close")
    utilization = (used * 100 / total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return areas, utilization


@precise
def quantities(sheet: SheetSpec, per_sheet: int, demand: Decimal | int, reject: Decimal | int = Decimal(0), pieces_per_blank: int = 1) -> dict[str, Any]:
    """pieces_per_blank is u: cans per blank when demand is in cans, else 1."""
    demand, reject = Decimal(demand), Decimal(reject)
    if demand <= 0:
        raise EngineError("E-INPUT", "Quantity must be greater than zero", "quantity")
    if reject < 0:
        raise EngineError("E-INPUT", "Reject allowance cannot be negative", "reject_allowance")
    yield_per_sheet = per_sheet * pieces_per_blank
    sheets = ceil(demand * (1 + reject) / yield_per_sheet)  # BR-06
    mass = sheets * sheet.area * sheet.thickness * STEEL_DENSITY * Decimal("1e-9")
    return {"sheets": sheets, "surplus": int(sheets * yield_per_sheet - demand), "mass_kg": mass}
