"""Estimation rules with no database access (requirements §13, FS §15–17)."""
from __future__ import annotations

from typing import Any, Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal

from estimation.models import Material as M

COVER_ALLOWANCE = Decimal("0.01")  # bought covers (FS §15.3)
QTY = Decimal("0.000001")
MONEY = Decimal("0.01")

UNITS = {m: "kg" for m in M.values}
UNITS.update({M.TINPLATE: "t", M.ECCS: "t", M.THINNER: "l", M.NITROGEN: "l",
              M.PALLET: "pc", M.FRAME: "pc", M.LAYER_PAD: "pc", M.STRAPPING: "m",
              M.COVER_EOE: "pc", M.COVER_END: "pc"})
NATURE_MATERIAL = {"1": M.TINPLATE, "2": M.ECCS}
COATINGS = {  # by part kind (FS §15.1)
    "body": (M.VARNISH_INTERNAL, M.WHITE_EXTERNAL, M.VARNISH_OVERPRINT),
    "end": (M.VARNISH_INTERNAL, M.VARNISH_OVERPRINT),
    "eoe": (M.VARNISH_INTERNAL, M.VARNISH_OVERPRINT),
    "drd": (M.VARNISH_INTERNAL,),
}
COVER_MATERIALS = {"end": (M.COMPOUND,), "eoe": (M.COMPOUND, M.VARNISH_REPAIR, M.TAB_STRIP)}
# Order matters: thinner is proportional to the seam varnish.
WELDING = (M.COPPER_WIRE, M.SEAM_POWDER, M.SEAM_VARNISH, M.THINNER, M.NITROGEN)
PACKAGING = (M.PALLET, M.FRAME, M.LAYER_PAD, M.STRETCH_FILM, M.STRAPPING)


# Rate bases each material can be calculated with. Sheet steel and bought covers have none.
BASES: dict[str, tuple[str, ...]] = {m: ("g_m2",) for m in (M.VARNISH_INTERNAL, M.WHITE_EXTERNAL, M.VARNISH_OVERPRINT)}
BASES.update({m: ("g_cover", "g_can") for m in (M.COMPOUND, M.VARNISH_REPAIR)})
BASES.update({m: ("per_million",) for m in (M.TAB_STRIP, *PACKAGING)})
BASES.update({M.COPPER_WIRE: ("g_can",), M.SEAM_POWDER: ("g_can",),
              M.SEAM_VARNISH: ("g_can",), M.THINNER: ("l_kg",), M.NITROGEN: ("l_can",)})
BOUGHT_COVERS = (M.COVER_EOE, M.COVER_END)


def part_kinds(material: str) -> set[str]:
    """Part kinds a rate for `material` may be restricted to."""
    return {kind for table in (COATINGS, COVER_MATERIALS)
            for kind, materials in table.items() if material in materials}


def price_units(material: str) -> tuple[str, ...]:
    unit = UNITS[material]
    extra = {M.STRAPPING: ("roll",), M.THINNER: ("kg",)}.get(material) or ()  # type: ignore[call-overload]  # keys are str enums
    return (unit, *extra, *{"t": ("kg",), "kg": ("t",)}.get(unit, ()))


def quantize(value: Decimal, step: Decimal = QTY) -> Decimal:
    return value.quantize(step, rounding=ROUND_HALF_UP)


def rate_quantity(basis: str, value: Decimal, *, cans: int = 0, area_m2: Decimal | int = 0, base_kg: Decimal | int = 0) -> Decimal:
    """Quantity in kg, L, pieces or m according to the rate basis."""
    if basis == "g_m2":
        return value * area_m2 / 1000
    if basis in ("g_cover", "g_can"):
        return value * cans / 1000
    if basis == "l_can":
        return value * cans
    if basis == "l_kg":
        return value * base_kg
    return value * cans / 1_000_000  # per_million


def cost_of(quantity: Decimal, unit: str, amount: Decimal, price_unit: str) -> Decimal | None:
    """None when the price unit cannot value the quantity (e.g. strapping per roll)."""
    factor: Decimal | int | None = {(unit, unit): 1, ("t", "kg"): 1000, ("kg", "t"): Decimal("0.001")}.get(  # type: ignore[assignment]  # int and Decimal factors
        (unit, price_unit))
    return None if factor is None else quantize(quantity * amount * factor, MONEY)


# --- Hours (FS §17 step 6) -------------------------------------------------

def _decimal(speeds: Mapping[str, Any], key: str) -> Decimal | None:
    value = speeds.get(key)
    return Decimal(str(value)) if value else None


def line_hours(cans: int, cans_per_min: Decimal, efficiency: Decimal) -> Decimal:
    return Decimal(cans) / (60 * cans_per_min * efficiency)


def slit_hours(sheets: int, flans_per_strip: Any, speeds: Mapping[str, Any]) -> Decimal | None:
    per_min, strokes = _decimal(speeds, "sheets_per_min"), _decimal(speeds, "strokes_per_min")
    if not (per_min and strokes and flans_per_strip):
        return None
    return Decimal(sheets) / (60 * min(per_min, strokes / flans_per_strip))


def shear_hours(sheets: int, feed_mm: Decimal, speeds: Mapping[str, Any]) -> Decimal | None:
    cuts, metres = _decimal(speeds, "cuts_per_min"), _decimal(speeds, "m_per_min")
    if not (cuts and metres):
        return None
    return Decimal(sheets) / (60 * min(cuts, metres * 1000 / feed_mm))


def outside_limits(kind: str, limits: Mapping[str, Any], values: Mapping[str, Any]) -> list[str]:
    """Names of the values outside `limits` ({name: [min, max]})."""
    def out(value: Decimal, bounds: Sequence[Any]) -> bool:
        return not Decimal(str(bounds[0])) <= value <= Decimal(str(bounds[1]))

    failed = []
    if kind == "coater" and "width" in limits and "length" in limits:
        # A press sheet may be fed in either orientation.
        sides = sorted((values["width"], values["length"]))
        bounds = sorted((limits["width"], limits["length"]))
        if any(out(v, b) for v, b in zip(sides, bounds)):
            failed.append("sheet")
        limits = {k: v for k, v in limits.items() if k not in ("width", "length")}
    failed += [name for name, bounds in limits.items()
               if values.get(name) is not None and out(values[name], bounds)]
    return failed
