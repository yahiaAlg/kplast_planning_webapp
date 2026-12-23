"""calculate() and compare(): the engine's public entry points."""
from __future__ import annotations

from typing import Any
from .types import ProductSpec, SheetSpec, TemplateParams
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Optional

from . import ENGINE_VERSION
from .balance import area_balance, quantities
from .numbers import out, precise
from .registry import STRATEGIES, get_strategy
from .types import EngineError, LayoutResult
from .validation import validate


@dataclass
class PlanResult:
    layout: LayoutResult
    areas: dict
    utilization_pct: Decimal
    quantities: Optional[dict]
    data_status: str                   # "drawing-validated" | "computed"
    warnings: list = field(default_factory=list)

    def _rounded_areas(self) -> dict:
        """The waste remainder absorbs rounding, so the printed balance still closes."""
        areas = {k: Decimal(out(v)) for k, v in self.areas.items()}
        last = "edge_trim" if "edge_trim" in areas else "trim"
        areas[last] = areas["sheet"] - areas["product"] - areas.get("skeleton", 0)
        return {k: out(v) for k, v in areas.items()}

    def to_dict(self) -> dict:
        """API shape (§12); decimals as strings. The caller adds catalogue_version and psf_code."""
        info = self.layout.info
        result = {"pieces_per_sheet": self.layout.count,
                  "utilization_pct": str(self.utilization_pct)}
        for key in ("columns", "rows", "n", "m", "cutters"):
            if key in info:
                result[key] = info[key]
        for key in ("pitch_x", "pitch_y", "width_residual", "length_residual"):
            if key in info:
                result[key] = out(info[key])
        if self.quantities:
            result.update(self.quantities, mass_kg=out(self.quantities["mass_kg"]))
        return {"engine_version": ENGINE_VERSION, "strategy": self.layout.strategy,
                "data_status": self.data_status, "result": result,
                "area_mm2": self._rounded_areas(),
                "geometry": self.layout.to_dict(), "warnings": list(self.warnings)}


@precise
def calculate(sheet: SheetSpec, product: ProductSpec, params: TemplateParams, strategy: str, demand: Decimal | int | None = None, reject: Decimal | int = Decimal(0), unit: str = "blanks") -> PlanResult:
    """Return a validated plan, or raise EngineError: invalid geometry is never returned."""
    layout = get_strategy(strategy, sheet, product).layout(sheet, product, params)
    issues = validate(layout, sheet, product, params)
    if issues:
        error = EngineError(issues[0].code, issues[0].message)
        error.issues = issues
        raise error
    if not layout.count:
        raise EngineError("E-GEOM-OUT", "No blank fits on this sheet")
    areas, utilization = area_balance(layout, sheet, product)
    needed = None
    if demand is not None:
        per_blank = product.cans_per_blank if unit == "cans" else 1
        needed = quantities(sheet, layout.count, demand, reject, per_blank)
    validated = params.drawing_validated
    warnings = [] if validated else [{"code": "W-COMPUTED", "severity": "warning"}]
    return PlanResult(layout, areas, utilization, needed,
                      "drawing-validated" if validated else "computed", warnings)


def computed_params(params: TemplateParams) -> TemplateParams:
    """Keep web and margins; drop what only proves the drawing layout."""
    return replace(params, n=None, m=None, columns=None, rows=None,
                   expected_count=None, drawing_validated=False)


@precise
def compare(sheet: SheetSpec, product: ProductSpec, params: TemplateParams, demand: Decimal | int | None = None, reject: Decimal | int = Decimal(0), unit: str = "blanks",
            template_strategy: str | None = None) -> dict[str, Any]:
    """Every strategy that supports the pair. Never claims an optimum."""
    entries: list[dict[str, Any]] = []
    best = None
    for code, strategy in STRATEGIES.items():
        if not strategy.supports(sheet, product):
            continue
        used = params if code == template_strategy else computed_params(params)
        try:
            plan = calculate(sheet, product, used, code, demand, reject, unit)
        except EngineError as error:
            entries.append({"strategy": code, "error": {"code": error.code,
                                                       "message": error.message}})
            continue
        entry = {"strategy": code, "pieces_per_sheet": plan.layout.count,
                 "utilization_pct": str(plan.utilization_pct),
                 "residual_area_mm2": out(plan.areas["sheet"] - plan.areas["product"]),
                 "validation": plan.data_status}
        if plan.quantities:
            entry.update(sheets=plan.quantities["sheets"],
                         mass_kg=out(plan.quantities["mass_kg"]))
        entries.append(entry)
        rank = (plan.layout.count, plan.data_status == "drawing-validated")
        if best is None or rank > best[0]:
            best = (rank, code)
    return {"engine_version": ENGINE_VERSION,
            "evaluated_strategies": [e["strategy"] for e in entries],
            "entries": entries, "best_among_evaluated": best[1] if best else None}
