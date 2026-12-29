"""Raw material designation (FS §6.3), coil side margins and the steel a coil uses (FS §6.6).
Pure Python."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from engine.balance import STEEL_DENSITY
from engine.numbers import EPS, TWO, ZERO, precise
from engine.types import EngineError

TYPES = {"1": "Fer Blanc", "2": "Fer ECCS"}
FORMS = {"coil": "B", "bundle": "F"}


def mm(value: Decimal, places: int = 0) -> str:
    """Decimal comma, at least `places` decimals, no other trailing zeros."""
    whole, _, fraction = format(value.quantize(EPS, ROUND_HALF_UP), "f").partition(".")
    fraction = fraction.rstrip("0").ljust(places, "0")
    return f"{whole},{fraction}" if fraction else whole


def designation(nature: str, supply_form: str, thickness: Decimal, width: Decimal,
                sheet_length: Decimal | None = None, type_name: str | None = None) -> str:
    size = f"{mm(thickness, 2)}x{mm(width)}"
    if supply_form == "bundle" and sheet_length is not None:
        size += f"x{mm(sheet_length)}"
    return f"{type_name or TYPES[nature]} Nu {FORMS[supply_form]} {size}mm"


@precise
def sheet_width(coil_width: Decimal, mode: str = "none", percent: Decimal | None = None,
                left: Decimal = ZERO, right: Decimal = ZERO) -> Decimal:
    """Width left once the side strips are cut. `both` takes `left` for each side."""
    if mode == "none":
        width = coil_width
    elif mode == "percent":
        if percent is None or percent < 0:
            raise EngineError("E-INPUT", "A margin percentage of 0 or more is required.",
                              "margin_percent")
        width = coil_width * (1 - percent / 100)
    elif mode in ("both", "each"):
        other = left if mode == "both" else right
        if left < 0 or other < 0:
            raise EngineError("E-INPUT", "Margins cannot be negative.", "margin_left")
        width = coil_width - (left * TWO if mode == "both" else left + other)
    else:
        raise EngineError("E-INPUT", "Unknown margin mode.", "margin_mode")
    width = width.quantize(EPS, ROUND_HALF_UP)
    if width <= 0:
        raise EngineError("E-INPUT", "Margins must leave a positive width.", "margin_mode")
    return width


@precise
def coil_usage(sheets: int, coil_width: Decimal, width: Decimal, length: Decimal,
               thickness: Decimal) -> dict[str, Decimal]:
    """Masses in kg. `width` is the sheet width after margins, `length` is SL, or Ws of a scroll
    sheet. Margin scrap is outside the sheet area balance (BR-27)."""
    per_mm2 = thickness * STEEL_DENSITY * Decimal("1e-9")
    coil, sheet = (sheets * w * length * per_mm2 for w in (coil_width, width))
    return {"coil_kg": coil, "sheet_kg": sheet, "scrap_kg": coil - sheet}
