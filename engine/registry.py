"""A new geometry is added here without changing existing strategies."""
from __future__ import annotations

from .types import LayoutStrategy, ProductSpec, SheetSpec
from .disc import StaggeredRect, StaggeredScroll, StraightGrid
from .flan import FlanGuillotine
from .types import EngineError

STRATEGIES = {s.code: s for s in (
    FlanGuillotine(), StaggeredScroll(), StaggeredRect(), StraightGrid())}


def get_strategy(code: str, sheet: SheetSpec, product: ProductSpec) -> LayoutStrategy:
    strategy = STRATEGIES.get(code)
    if strategy is None or not strategy.supports(sheet, product):
        raise EngineError("E-STRATEGY", f"Strategy {code} does not apply", "strategy")
    return strategy
